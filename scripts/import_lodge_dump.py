"""Load the legacy lodge pg_dump into erp_platform.

Lodge domain tables go to `lodge.*`; the shared accounting rows they reference
(ledger / payment-mode ids) are reconciled into `core.*` so the foreign keys
resolve. Core masters (users, roles, menus, parties, company profile) are
already seeded in erp_platform and are intentionally not overwritten.

Usage:
    python scripts/import_lodge_dump.py [--dry-run] [path/to/lodge.sql]
"""
from __future__ import annotations

import asyncio
import sys
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID

import asyncpg

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "core"), str(REPO / "apps" / "api")]

DEFAULT_DUMP = Path(r"D:\backups\sankalpa_16122026.sql")
DATABASE = "postgresql://postgres:postpass@127.0.0.1:5432/erp_platform"

LODGE_TABLES = [
    "room_types", "rooms", "guests", "stays", "stay_rooms", "stay_advances",
    "extra_beds", "food_bills", "party_halls", "party_hall_bookings",
    "room_bookings", "room_booking_rooms", "room_booking_advances", "gst_slabs",
    "lodge_settings",
]

CORE_TABLES = ["payment_modes", "ledgers", "cashbook_vouchers", "cashbook_voucher_lines"]

UPSERT_KEYS = {
    "room_types": ["code"],
    "rooms": ["room_number"],
    "guests": ["mobile"],
    "stays": ["stay_number"],
    "stay_advances": ["receipt_number"],
    "party_halls": ["code"],
    "party_hall_bookings": ["booking_number"],
    "room_bookings": ["booking_number"],
    "room_booking_advances": ["receipt_number"],
    "lodge_settings": ["code"],
}

REPLACE_TABLES = {"gst_slabs"}

LEDGER_CODE_ALIASES = {
    "ROOM-INCOME": "4",
    "FOOD-INCOME": "5",
    "HALL-INCOME": "6",
}


def unescape_field(raw: str):
    if raw == r"\N":
        return None
    out: list[str] = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        if i + 1 >= len(raw):
            out.append("\\")
            break
        nxt = raw[i + 1]
        mapped = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "\\": "\\", "v": "\v"}
        if nxt in mapped:
            out.append(mapped[nxt])
            i += 2
            continue
        if nxt.isdigit():
            octal = nxt
            j = i + 2
            while j < len(raw) and len(octal) < 3 and raw[j].isdigit():
                octal += raw[j]
                j += 1
            out.append(chr(int(octal, 8)))
            i = j
            continue
        out.append(nxt)
        i += 2
    return "".join(out)


def parse_copy_blocks(path: Path) -> dict[str, tuple[list[str], list[list]]]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    blocks: dict[str, tuple[list[str], list[list]]] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.startswith("COPY public."):
            i += 1
            continue
        head = line[len("COPY public."):]
        table, rest = head.split(" (", 1)
        cols = rest.split(")", 1)[0].split(", ")
        rows: list[list] = []
        i += 1
        buf = ""
        while i < len(lines):
            piece = lines[i]
            i += 1
            buf = piece if not buf else buf + "\n" + piece
            if _copy_record_complete(buf):
                if buf == r"\.":
                    break
                rows.append([unescape_field(part) for part in buf.split("\t")])
                buf = ""
        blocks[table] = (cols, rows)
    return blocks


def _copy_record_complete(buf: str) -> bool:
    if buf == r"\.":
        return True
    escapes = 0
    for ch in reversed(buf):
        if ch == "\\":
            escapes += 1
        else:
            break
    return escapes % 2 == 0


def coerce_by_type(type_name: str, value):
    if value is None or value == "":
        return None
    if type_name == "uuid":
        try:
            return UUID(value)
        except (ValueError, AttributeError):
            return value
    if type_name == "boolean":
        return value in ("t", "true", "True", "1")
    if type_name == "date":
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            return str(value)[:10]
    if type_name in ("time without time zone", "time with time zone"):
        s = str(value)
        return time.fromisoformat(s[:5] if len(s) >= 5 else s)
    if type_name in ("timestamp without time zone", "timestamp with time zone"):
        raw = str(value).replace(" ", "T")
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            return raw
    if type_name in ("integer", "smallint", "bigint"):
        try:
            return int(Decimal(str(value)))
        except (ValueError, TypeError, InvalidOperation):
            return 0
    if type_name in ("numeric", "decimal"):
        try:
            return Decimal(str(value))
        except (ValueError, TypeError, InvalidOperation):
            return Decimal("0")
    return value


async def table_columns(conn, schema: str, table: str) -> list[dict]:
    rows = await conn.fetch(
        "select column_name, data_type, is_nullable, column_default "
        "from information_schema.columns "
        "where table_schema = $1 and table_name = $2 order by ordinal_position",
        schema, table,
    )
    return [dict(r) for r in rows]


def build_rows(cols: list[str], raw: list[list], target: list[dict]) -> tuple[list[str], list[tuple]]:
    idx = {c: i for i, c in enumerate(cols)}
    types = {c["column_name"]: c["data_type"] for c in target}
    insert_cols = [
        c["column_name"] for c in target
        if c["column_name"] in idx or c["column_name"] not in ("created_at", "updated_at")
    ]
    rows = []
    for r in raw:
        if len(r) != len(cols):
            raise SystemExit(f"row has {len(r)} fields, expected {len(cols)}")
        rows.append(tuple(
            coerce_by_type(types[c], r[idx[c]] if c in idx else None) for c in insert_cols
        ))
    return insert_cols, rows


def validate(table: str, insert_cols: list[str], rows: list[tuple], target: list[dict]) -> None:
    required = {
        c["column_name"] for c in target
        if c["is_nullable"] == "NO" and c["column_default"] is None
        and c["column_name"] not in ("id", "created_at", "updated_at")
    }
    missing = required - set(insert_cols)
    if missing:
        raise SystemExit(f"{table}: target requires columns not present in dump: {sorted(missing)}")
    idx = {c: i for i, c in enumerate(insert_cols)}
    for n, row in enumerate(rows, start=1):
        for col in sorted(required):
            if row[idx[col]] is None:
                raise SystemExit(f"{table}: row {n} has NULL in required column {col}")


def remap(rows: list[tuple], cols: list[str], id_map: dict[str, UUID], table: str) -> list[tuple]:
    if not id_map:
        return rows
    idx = {c: i for i, c in enumerate(cols)}
    out = []
    for row in rows:
        row = list(row)
        for col in ("payment_mode_id", "ledger_id"):
            if col in idx and row[idx[col]] is not None:
                key = str(row[idx[col]])
                if key not in id_map:
                    raise SystemExit(f"{table}: {col} {key} has no counterpart in core")
                row[idx[col]] = id_map[key]
        out.append(tuple(row))
    return out


async def compute_id_maps(conn, blocks: dict) -> dict[str, dict[str, UUID]]:
    """Read-only id maps used by --dry-run to validate foreign keys."""
    pm_map: dict[str, UUID] = {}
    led_map: dict[str, UUID] = {}

    if "ledgers" in blocks:
        cols, raw = blocks["ledgers"]
        target = await table_columns(conn, "core", "ledgers")
        _, rows = build_rows(cols, raw, target)
        existing = {r["code"]: r["id"] for r in await conn.fetch("select id, code from core.ledgers")}
        for row, rec in zip(rows, (dict(zip(cols, r)) for r in raw)):
            code = LEDGER_CODE_ALIASES.get(rec["code"], rec["code"])
            led_map[str(rec["id"])] = existing.get(code, rec["id"])

    if "payment_modes" in blocks:
        cols, raw = blocks["payment_modes"]
        target = await table_columns(conn, "core", "payment_modes")
        _, rows = build_rows(cols, raw, target)
        existing = {r["code"]: r["id"] for r in await conn.fetch("select id, code from core.payment_modes")}
        for row, rec in zip(rows, (dict(zip(cols, r)) for r in raw)):
            pm_map[str(rec["id"])] = existing.get(rec["code"], rec["id"])

    return {"payment_modes": pm_map, "ledgers": led_map}


async def ensure_core_rows(conn, blocks: dict) -> dict[str, dict[str, UUID]]:
    """Create/align ledger and payment-mode rows so lodge foreign keys resolve."""
    pm_map: dict[str, UUID] = {}
    led_map: dict[str, UUID] = {}

    if "ledgers" in blocks:
        cols, raw = blocks["ledgers"]
        target = await table_columns(conn, "core", "ledgers")
        _, rows = build_rows(cols, raw, target)
        existing = {r["code"]: r["id"] for r in await conn.fetch("select id, code from core.ledgers")}
        for row, rec in zip(rows, (dict(zip(cols, r)) for r in raw)):
            target_code = LEDGER_CODE_ALIASES.get(rec["code"], rec["code"])
            core_id = existing.get(target_code)
            if core_id is None:
                core_id = await conn.fetchval(
                    "insert into core.ledgers "
                    "(id, code, name, group_name, ledger_type, opening_balance, opening_type, "
                    "is_cash, is_bank, is_party_deposit, sort_order, is_active, created_at, updated_at) "
                    "values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14) "
                    "on conflict (id) do nothing returning id",
                    row[0], rec["code"], rec["name"], rec["group_name"], rec["ledger_type"],
                    row[5], row[6], row[7], row[8], row[9], row[10], row[11], row[12], row[13],
                )
                if core_id is None:
                    core_id = await conn.fetchval("select id from core.ledgers where id = $1", row[0])
            existing[target_code] = core_id
            led_map[str(rec["id"])] = core_id

    if "payment_modes" in blocks:
        cols, raw = blocks["payment_modes"]
        target = await table_columns(conn, "core", "payment_modes")
        _, rows = build_rows(cols, raw, target)
        existing = {r["code"]: r["id"] for r in await conn.fetch("select id, code from core.payment_modes")}
        for row, rec in zip(rows, (dict(zip(cols, r)) for r in raw)):
            core_id = existing.get(rec["code"])
            if core_id is None:
                ledger_id = row[5]
                if ledger_id is not None:
                    ledger_id = led_map.get(str(ledger_id), ledger_id)
                core_id = await conn.fetchval(
                    "insert into core.payment_modes "
                    "(id, code, name, is_cash, is_credit, ledger_id, sort_order, is_active, "
                    "created_at, updated_at) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10) "
                    "on conflict (id) do nothing returning id",
                    row[0], rec["code"], rec["name"], row[3], row[4], ledger_id,
                    row[6], row[7], row[8], row[9],
                )
                if core_id is None:
                    core_id = await conn.fetchval(
                        "select id from core.payment_modes where id = $1", row[0]
                    )
            existing[rec["code"]] = core_id
            pm_map[str(rec["id"])] = core_id

    return {"payment_modes": pm_map, "ledgers": led_map}


async def insert_rows(conn, schema: str, table: str, cols: list[str], rows: list[tuple],
                     key: list[str] | None) -> int:
    if not rows:
        return 0
    if key:
        updates = [c for c in cols if c not in key]
        collist = ", ".join(cols)
        placeholders = ", ".join(f"${i}" for i in range(1, len(cols) + 1))
        sql = f"INSERT INTO {schema}.{table} ({collist}) VALUES ({placeholders})"
        if updates:
            sql += " ON CONFLICT (" + ", ".join(key) + ") DO UPDATE SET " + ", ".join(
                f"{c} = EXCLUDED.{c}" for c in updates
            )
        await conn.executemany(sql, rows)
    else:
        await conn.copy_records_to_table(
            table, schema_name=schema, records=rows, columns=cols,
        )
    return len(rows)


async def load(path: Path, dry_run: bool) -> None:
    blocks = parse_copy_blocks(path)
    missing = [t for t in LODGE_TABLES + CORE_TABLES if t not in blocks]
    if missing:
        print(f"Note: dump missing COPY blocks for: {', '.join(missing)} (skipping)")

    conn = await asyncpg.connect(DATABASE)
    try:
        if dry_run:
            id_maps = await compute_id_maps(conn, blocks)
        else:
            async with conn.transaction():
                id_maps = await ensure_core_rows(conn, blocks)

        order = [
            "room_types", "rooms", "guests", "stays", "stay_rooms", "stay_advances",
            "extra_beds", "food_bills", "party_halls", "party_hall_bookings",
            "room_bookings", "room_booking_rooms", "room_booking_advances", "gst_slabs",
            "lodge_settings",
        ]
        counts: dict[str, int] = {}
        async with conn.transaction():
            for table in order:
                if table not in blocks:
                    continue
                cols, raw = blocks[table]
                target = await table_columns(conn, "lodge", table)
                insert_cols, rows = build_rows(cols, raw, target)
                validate(table, insert_cols, rows, target)
                if table in ("stay_advances", "room_booking_advances"):
                    rows = remap(rows, insert_cols, id_maps["payment_modes"], table)
                if table in REPLACE_TABLES and not dry_run:
                    await conn.execute(f"delete from lodge.{table}")
                key = None if dry_run else UPSERT_KEYS.get(table, ["id"])
                counts[table] = len(rows) if dry_run else await insert_rows(
                    conn, "lodge", table, insert_cols, rows, key
                )

            for table in ("cashbook_vouchers", "cashbook_voucher_lines"):
                if table not in blocks:
                    continue
                cols, raw = blocks[table]
                target = await table_columns(conn, "core", table)
                insert_cols, rows = build_rows(cols, raw, target)
                validate(table, insert_cols, rows, target)
                if table == "cashbook_voucher_lines":
                    rows = remap(rows, insert_cols, id_maps["ledgers"], table)
                counts[table] = len(rows) if dry_run else await insert_rows(
                    conn, "core", table, insert_cols, rows, ["id"]
                )

        print(f"{'DRY RUN' if dry_run else 'Imported'} from {path}")
        for table, n in counts.items():
            schema = "core" if table in CORE_TABLES else "lodge"
            print(f"  {schema}.{table}: {n}")
    finally:
        await conn.close()


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry_run = "--dry-run" in sys.argv
    path = Path(args[0]) if args else DEFAULT_DUMP
    if not path.is_file():
        raise SystemExit(f"Dump not found: {path}")
    asyncio.run(load(path, dry_run))


if __name__ == "__main__":
    main()