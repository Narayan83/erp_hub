"""MS Access (.mdb / .accdb) -> PostgreSQL migration for GenERP.

Migrates Product Master from the legacy desktop MDB file.

Reads `cmaster` where `mrk = 0` and `sw = 'IT'` and writes rows into the
`products` table. Uses 32-bit Windows PowerShell (.NET OleDb / Odbc) to read
.mdb/.accdb files read-only and stream rows to temporary UTF-8 CSV files — zero
extra Python packages or 64-bit Access drivers required.

The maintenance password is the same as Reset Database (company_reset_password,
default "2015").
"""

from __future__ import annotations

import asyncio
import base64
import csv
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Awaitable, Callable
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from modules.generp.ge.config import get_settings
from modules.generp.ge.services.product_codes import next_product_code

ProgressCallback = Callable[[dict[str, Any]], Awaitable[None]]

MDB_TABLES_CATALOG: list[dict[str, Any]] = [
    {
        "key": "cmaster",
        "label": "Product Master (CMASTER, sw='IT', mrk=0)",
        "mdb_table": "CMASTER",
        "group": "Masters",
        "default_selected": True,
        "notes": "Imports CMASTER rows (mrk=0, sw='IT') into Product Master.",
    },
]

MIGRATE_ORDER = ["cmaster"]

# ---------------------------------------------------------------------------
# Background job state (polled by UI) & temporary upload store
# ---------------------------------------------------------------------------

_job_lock = threading.Lock()
_job_state: dict[str, Any] = {
    "running": False,
    "done": False,
    "percent": 0,
    "message": "",
    "error": None,
    "log_lines": [],
    "summary": None,
}

_upload_lock = threading.Lock()
_uploaded_files: dict[str, dict[str, Any]] = {}
_UPLOAD_TTL_SECONDS = 3600 * 4  # 4 hours


def display_postgres_url(raw_url: str | None = None) -> str:
    import re

    url = ""
    if raw_url:
        url = raw_url.strip()
    if not url:
        try:
            url = (get_settings().database_url or "").strip()
        except AttributeError:
            url = ""
    if not url:
        url = "postgresql+asyncpg://postgres:postpass@127.0.0.1:5432/erp_platform"
    return re.sub(r"://([^:@/]+):([^@/]+)@", r"://\1:***@", url)


def job_status() -> dict[str, Any]:
    with _job_lock:
        return {
            **_job_state,
            "log_lines": list(_job_state["log_lines"]),
        }


def mark_started() -> None:
    with _job_lock:
        _job_state.update(
            running=True,
            done=False,
            percent=1,
            message="Starting MDB migration…",
            error=None,
            log_lines=["Starting MDB migration…"],
            summary=None,
        )


def _update_job(
    *,
    percent: int | None = None,
    message: str | None = None,
    log_line: str | None = None,
    done: bool | None = None,
    running: bool | None = None,
    error: str | None = None,
    summary: dict[str, Any] | None = None,
) -> None:
    with _job_lock:
        if percent is not None:
            _job_state["percent"] = max(0, min(100, int(percent)))
        if message is not None:
            _job_state["message"] = message
        if log_line:
            _job_state["log_lines"].append(log_line)
        if done is not None:
            _job_state["done"] = done
        if running is not None:
            _job_state["running"] = running
        if error is not None:
            _job_state["error"] = error
        if summary is not None:
            _job_state["summary"] = summary


def mark_failed(message: str) -> None:
    _update_job(
        running=False,
        done=True,
        error=message,
        message=message,
        log_line=f"Error: {message}",
    )


def register_uploaded_mdb(temp_path: str, original_name: str, size_bytes: int) -> str:
    _cleanup_stale_uploads()
    token = str(uuid4())
    with _upload_lock:
        _uploaded_files[token] = {
            "path": temp_path,
            "name": original_name,
            "size": size_bytes,
            "created_at": time.time(),
        }
    return token


def resolve_mdb_path(file_token: str | None = None, mdb_path: str | None = None) -> str:
    if file_token:
        with _upload_lock:
            entry = _uploaded_files.get(file_token.strip())
        if not entry or not os.path.isfile(entry["path"]):
            raise ValueError(
                "Uploaded MDB file session expired or not found. Please select and test the MDB file again."
            )
        return str(entry["path"])
    cleaned = (mdb_path or "").strip().strip('"').strip("'")
    if not cleaned:
        raise ValueError("Select an MDB file or enter a valid MDB file path.")
    if not os.path.isfile(cleaned):
        raise ValueError(f"MDB file not found: {cleaned}")
    return cleaned


def _cleanup_stale_uploads() -> None:
    now = time.time()
    expired: list[str] = []
    with _upload_lock:
        for token, info in list(_uploaded_files.items()):
            if now - float(info.get("created_at", 0)) > _UPLOAD_TTL_SECONDS:
                expired.append(info["path"])
                _uploaded_files.pop(token, None)
    for path in expired:
        try:
            parent = Path(path).parent
            if parent.name.startswith("generp_mdb_upload_"):
                shutil.rmtree(parent, ignore_errors=True)
            elif os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Windows 32-bit PowerShell (.NET OleDb / Odbc) MDB reader
# ---------------------------------------------------------------------------

def _powershell_exe() -> str:
    sys_root = os.environ.get("SystemRoot") or r"C:\Windows"
    ps32 = os.path.join(sys_root, "SysWOW64", "WindowsPowerShell", "v1.0", "powershell.exe")
    if os.path.isfile(ps32):
        return ps32
    ps64 = os.path.join(sys_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    if os.path.isfile(ps64):
        return ps64
    found = shutil.which("powershell")
    if found:
        return found
    raise RuntimeError("Windows PowerShell is required to read MS Access (.mdb) files.")


_PS_OPEN_FUNC = r"""
$ErrorActionPreference = 'Stop'
$mdbPath = $env:GE_MDB_PATH
$mdbPwd  = $env:GE_MDB_PWD

function Open-MdbConnection {
    param([string]$Path, [string]$Password)
    $ext = [System.IO.Path]::GetExtension($Path).ToLowerInvariant()
    $oleProviders = if ($ext -eq '.accdb') {
        @('Microsoft.ACE.OLEDB.16.0', 'Microsoft.ACE.OLEDB.12.0')
    } else {
        @('Microsoft.Jet.OLEDB.4.0', 'Microsoft.ACE.OLEDB.12.0', 'Microsoft.ACE.OLEDB.16.0')
    }
    $odbcDrivers = @('Microsoft Access Driver (*.mdb, *.accdb)', 'Microsoft Access Driver (*.mdb)')

    function Try-Open-OleDb {
        param([string]$Prov, [string]$Pwd)
        $b = New-Object System.Data.OleDb.OleDbConnectionStringBuilder
        $b['Provider'] = $Prov
        $b['Data Source'] = $Path
        $b['Mode'] = 'Read'
        if ($Pwd) {
            $b['Jet OLEDB:Database Password'] = $Pwd
        }
        $conn = New-Object System.Data.OleDb.OleDbConnection($b.ConnectionString)
        $conn.Open()
        return @{ Conn = $conn; Kind = 'OleDb'; Driver = $Prov }
    }

    function Try-Open-Odbc {
        param([string]$Drv, [string]$Pwd)
        $b = New-Object System.Data.Odbc.OdbcConnectionStringBuilder
        $b['Driver'] = $Drv
        $b['Dbq'] = $Path
        $b['ReadOnly'] = 1
        if ($Pwd) {
            $b['Pwd'] = $Pwd
        }
        $conn = New-Object System.Data.Odbc.OdbcConnection($b.ConnectionString)
        $conn.Open()
        return @{ Conn = $conn; Kind = 'Odbc'; Driver = $Drv }
    }

    $lastErr = $null

    # 1) Try without password first (covers unprotected .mdb files)
    foreach ($prov in $oleProviders) {
        try { return Try-Open-OleDb -Prov $prov -Pwd $null } catch {
            $msg = $_.Exception.Message
            if ($_.Exception.InnerException) { $msg = $_.Exception.InnerException.Message }
            $lastErr = "${prov}(no-pwd): $msg"
        }
    }
    foreach ($drv in $odbcDrivers) {
        try { return Try-Open-Odbc -Drv $drv -Pwd $null } catch {
            $msg = $_.Exception.Message
            if ($_.Exception.InnerException) { $msg = $_.Exception.InnerException.Message }
            $lastErr = "${drv}(no-pwd): $msg"
        }
    }

    # 2) If a password was supplied, try with it
    if ($Password) {
        foreach ($prov in $oleProviders) {
            try { return Try-Open-OleDb -Prov $prov -Pwd $Password } catch {
                $msg = $_.Exception.Message
                if ($_.Exception.InnerException) { $msg = $_.Exception.InnerException.Message }
                $lastErr = "${prov}(pwd): $msg"
                if ($msg -match 'Not a valid password|password|incorrect') {
                    # keep trying other providers; final error will surface below
                }
            }
        }
        foreach ($drv in $odbcDrivers) {
            try { return Try-Open-Odbc -Drv $drv -Pwd $Password } catch {
                $msg = $_.Exception.Message
                if ($_.Exception.InnerException) { $msg = $_.Exception.InnerException.Message }
                $lastErr = "${drv}(pwd): $msg"
                if ($msg -match 'Not a valid password|password|incorrect') {
                }
            }
        }
        throw "Invalid MDB password. Last error: $lastErr"
    }

    throw "Could not open MDB file. Install Microsoft Access Database Engine or check the file/password. Last error: $lastErr"
}
"""


def _run_ps(ps_body: str, extra_env: dict[str, str]) -> str:
    script = _PS_OPEN_FUNC + "\n" + ps_body
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    env = os.environ.copy()
    env.update(extra_env)
    proc = subprocess.run(
        [_powershell_exe(), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0:
        err_text = (proc.stderr or proc.stdout or "").strip()
        if err_text.startswith("#< CLIXML"):
            import re
            matches = re.findall(r"<S S=\"Error\">(.*?)</S>", err_text)
            if matches:
                err_text = "".join(matches).replace("_x000D__x000A_", "\n").strip()
        lines = [line.strip() for line in err_text.splitlines() if line.strip()]
        raise RuntimeError(lines[0] if lines else "Failed to read MDB file.")
    return proc.stdout


def inspect_mdb_sync(mdb_path: str, mdb_password: str) -> dict[str, Any]:
    """Open the MDB read-only and return available tables & row counts."""
    ps_body = r"""
$opened = Open-MdbConnection -Path $mdbPath -Password $mdbPwd
$conn = $opened.Conn
try {
    $schema = $conn.GetSchema('Tables')
    $tableNames = @()
    foreach ($r in $schema.Rows) {
        if ($r['TABLE_TYPE'] -eq 'TABLE') {
            $tableNames += [string]$r['TABLE_NAME']
        }
    }
    $tableNames = $tableNames | Sort-Object

    $counts = @{}
    foreach ($target in @('CMASTER')) {
        $matched = $tableNames | Where-Object { $_.ToUpperInvariant() -eq $target } | Select-Object -First 1
        if ($matched) {
            $cmd = $conn.CreateCommand()
            $cmd.CommandText = "SELECT COUNT(*) FROM [$matched]"
            $counts[$target] = [int]$cmd.ExecuteScalar()
        }
    }

    $out = @{
        driver = $opened.Driver
        tables = $tableNames
        counts = $counts
    }
    Write-Output ($out | ConvertTo-Json -Depth 4 -Compress)
} finally {
    $conn.Close()
}
"""
    import json

    stdout = _run_ps(
        ps_body,
        {"GE_MDB_PATH": mdb_path, "GE_MDB_PWD": mdb_password or ""},
    )
    json_line = ""
    for line in reversed(stdout.splitlines()):
        stripped = line.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            json_line = stripped
            break
    if not json_line:
        raise RuntimeError(f"Unexpected output while inspecting MDB: {stdout[:300]}")
    return json.loads(json_line)


def export_mdb_tables_to_csv_sync(
    mdb_path: str,
    mdb_password: str,
    table_queries: dict[str, str],
    out_dir: str,
) -> dict[str, str]:
    """Stream each SQL query from the MDB into a UTF-8 CSV file in out_dir."""
    import json

    spec_path = os.path.join(out_dir, "_export_spec.json")
    spec = {name: {"sql": sql, "out": os.path.join(out_dir, f"{name}.csv")} for name, sql in table_queries.items()}
    with open(spec_path, "w", encoding="utf-8") as fh:
        json.dump(spec, fh)

    ps_body = r"""
Add-Type -ReferencedAssemblies 'System.Data' -TypeDefinition @'
using System;
using System.Data;
using System.Globalization;
using System.IO;
using System.Text;

public static class GeMdbCsvExporter {
    private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

    private static string Escape(object v) {
        if (v == null || v is DBNull) return "";
        string s;
        if (v is DateTime) {
            s = ((DateTime)v).ToString("yyyy-MM-dd", Inv);
        } else if (v is IFormattable) {
            s = ((IFormattable)v).ToString(null, Inv);
        } else {
            s = v.ToString();
        }
        if (s.IndexOf('\r') >= 0) s = s.Replace("\r", " ");
        if (s.IndexOf('\n') >= 0) s = s.Replace("\n", " ");
        if (s.IndexOf(',') >= 0 || s.IndexOf('"') >= 0) {
            return "\"" + s.Replace("\"", "\"\"") + "\"";
        }
        return s;
    }

    public static int Export(IDbConnection conn, string sql, string outFile) {
        using (var cmd = conn.CreateCommand()) {
            cmd.CommandText = sql;
            using (var reader = cmd.ExecuteReader())
            using (var sw = new StreamWriter(outFile, false, new UTF8Encoding(false), 65536)) {
                int fc = reader.FieldCount;
                var vals = new object[fc];
                var sb = new StringBuilder(512);
                for (int i = 0; i < fc; i++) {
                    if (i > 0) sb.Append(',');
                    sb.Append(Escape(reader.GetName(i)));
                }
                sw.WriteLine(sb.ToString());
                int rows = 0;
                while (reader.Read()) {
                    reader.GetValues(vals);
                    sb.Clear();
                    for (int i = 0; i < fc; i++) {
                        if (i > 0) sb.Append(',');
                        sb.Append(Escape(vals[i]));
                    }
                    sw.WriteLine(sb.ToString());
                    rows++;
                }
                return rows;
            }
        }
    }
}
'@

$spec = Get-Content -LiteralPath $env:GE_MDB_SPEC -Raw -Encoding UTF8 | ConvertFrom-Json
$opened = Open-MdbConnection -Path $mdbPath -Password $mdbPwd
$conn = $opened.Conn
try {
    foreach ($prop in $spec.PSObject.Properties) {
        [void][GeMdbCsvExporter]::Export($conn, [string]$prop.Value.sql, [string]$prop.Value.out)
    }
    Write-Output 'OK'
} finally {
    $conn.Close()
}
"""
    _run_ps(
        ps_body,
        {
            "GE_MDB_PATH": mdb_path,
            "GE_MDB_PWD": mdb_password or "",
            "GE_MDB_SPEC": spec_path,
        },
    )
    return {name: info["out"] for name, info in spec.items()}


# ---------------------------------------------------------------------------
# Parsing & normalization helpers
# ---------------------------------------------------------------------------

def _clip(value: Any, max_len: int) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    return s[:max_len]


def _parse_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    s = str(value).strip()
    if not s:
        return default
    try:
        return int(Decimal(s))
    except (InvalidOperation, ValueError):
        return default


def _parse_decimal(value: Any, default: Decimal = Decimal("0")) -> Decimal:
    if value is None:
        return default
    s = str(value).strip()
    if not s:
        return default
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        return default


def _row_get(row: dict[str, str], *keys: str) -> str:
    for key in keys:
        if key in row:
            return row[key]
        low = key.lower()
        for rk, rv in row.items():
            if rk.lower() == low:
                return rv
    return ""


def _read_csv_rows(csv_path: str) -> list[dict[str, str]]:
    with open(csv_path, "r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------------------
# PostgreSQL lookups
# ---------------------------------------------------------------------------

async def _load_product_codes(session: AsyncSession) -> set[str]:
    res = await session.execute(text("SELECT code FROM products"))
    return {str(r[0]) for r in res.fetchall() if r[0]}


# ---------------------------------------------------------------------------
# Preview helper (API)
# ---------------------------------------------------------------------------

async def preview_mdb(
    mdb_path: str,
    mdb_password: str,
    session: AsyncSession,
) -> dict[str, Any]:
    info = await asyncio.to_thread(inspect_mdb_sync, mdb_path, mdb_password)
    counts = info.get("counts") or {}
    all_tables = info.get("tables") or []

    # Build a lookup for CMASTER row count
    master_count = 0
    master_found = False
    for tbl_name in all_tables:
        if tbl_name.upper() == "CMASTER":
            master_found = True
            master_count = int(counts.get("CMASTER", 0) or 0)
            break

    tables_out: list[dict[str, Any]] = []
    for tbl_name in all_tables:
        upper = tbl_name.upper()
        is_master = upper == "CMASTER"
        row_count = int(counts.get(upper, 0) or 0)
        tables_out.append(
            {
                "key": tbl_name.lower(),
                "label": tbl_name,
                "mdb_table": tbl_name,
                "group": "Tables",
                "default_selected": is_master,
                "exists": True,
                "source_rows": row_count,
                "count_label": f"{row_count:,} rows",
                "migratable": is_master,
                "notes": (
                    "Product Master — reads rows where mrk=0 and sw='IT'"
                    if is_master
                    else "Shown for reference; only Product Master (CMASTER) is migrated."
                ),
            }
        )

    # If CMASTER wasn't found, add it as a missing entry
    if not master_found:
        tables_out.append(
            {
                "key": "cmaster",
                "label": "CMASTER",
                "mdb_table": "CMASTER",
                "group": "Tables",
                "default_selected": True,
                "exists": False,
                "source_rows": 0,
                "count_label": "table missing",
                "migratable": True,
                "notes": "Product Master — table not found in this MDB file.",
            }
        )

    return {
        "ok": True,
        "driver": info.get("driver"),
        "mdb_tables": all_tables,
        "tables": tables_out,
        "target_url": display_postgres_url(),
    }


# ---------------------------------------------------------------------------
# Migration executor
# ---------------------------------------------------------------------------

async def _emit(
    progress: ProgressCallback | None,
    *,
    percent: int,
    message: str,
    log_line: str | None = None,
) -> None:
    _update_job(percent=percent, message=message, log_line=log_line)
    if progress is not None:
        await progress({"type": "progress", "percent": percent, "message": message})


async def _migrate_products_from_csv(
    session: AsyncSession,
    csv_path: str,
    *,
    replace_existing: bool,
    dry_run: bool,
    progress: ProgressCallback | None,
    pct_start: int,
    pct_end: int,
) -> dict[str, Any]:
    rows = _read_csv_rows(csv_path)
    total = len(rows)
    await _emit(
        progress,
        percent=pct_start,
        message=f"Product Master: loaded {total:,} rows from CMASTER",
        log_line=f"Product Master (CMASTER): {total:,} source rows.",
    )

    if dry_run:
        seen_codes: set[str] = set()
        valid = 0
        duplicates = 0
        for row in rows:
            mrk = str(_row_get(row, "mrk", "MRK") or "").strip()
            sw = str(_row_get(row, "sw", "SW") or "").strip()
            if mrk != "0" or sw.upper() != "IT":
                continue
            code = _clean_code(_row_get(row, "code", "CD", "ITEMCODE", "PRODUCTCODE"))
            if not code:
                continue
            if code in seen_codes:
                duplicates += 1
            else:
                seen_codes.add(code)
                valid += 1
        msg = f"Product Master (dry run): {valid:,} unique products ready ({duplicates:,} duplicate codes)."
        await _emit(progress, percent=pct_end, message=msg, log_line=msg)
        return {"source_rows": total, "imported": valid, "skipped": duplicates, "dry_run": True}

    if replace_existing:
        await session.execute(
            text("TRUNCATE TABLE product_images, product_barcodes, products RESTART IDENTITY CASCADE")
        )
        await session.commit()

    existing_codes = await _load_product_codes(session)
    imported = 0
    skipped = 0
    batch_size = 500
    product_batch: list[dict[str, Any]] = []
    seen_in_run: set[str] = set()
    now_dt = datetime.now()

    product_insert_sql = text(
        """
        INSERT INTO products (
            id, code, barcode, name, unit, hsn_code, item_type,
            purchase_price, sale_price, wholesale_price, mrp,
            opening_stock, current_stock, is_active, created_at, updated_at
        ) VALUES (
            :id, :code, :barcode, :name, :unit, :hsn_code, :item_type,
            :purchase_price, :sale_price, :wholesale_price, :mrp,
            :opening_stock, :current_stock, true, :created_at, NOW()
        )
        """
    )

    async def flush_batch() -> None:
        if product_batch:
            await session.execute(product_insert_sql, product_batch)
            product_batch.clear()
        await session.commit()

    for idx, row in enumerate(rows, start=1):
        mrk = str(_row_get(row, "mrk", "MRK") or "").strip()
        sw = str(_row_get(row, "sw", "SW") or "").strip()
        if mrk != "0" or sw.upper() != "IT":
            continue

        code = _clean_code(_row_get(row, "code", "CD", "ITEMCODE", "PRODUCTCODE"))
        if not code:
            skipped += 1
            continue

        if code in seen_in_run or code in existing_codes:
            skipped += 1
            continue
        seen_in_run.add(code)

        name = _clip(_row_get(row, "name", "ITEMNAME", "PRODUCTNAME", "PARTICULARS"), 200) or code
        unit = _clip(_row_get(row, "unit", "UOM", "UNIT"), 20) or "NOS"
        hsn = _clip(_row_get(row, "hsn", "hsn_code", "HSNCODE"), 20)
        purchase_price = _parse_decimal(_row_get(row, "purchase_price", "PURPRICE", "BUYRATE"), Decimal("0"))
        sale_price = _parse_decimal(_row_get(row, "sale_price", "SALEPRICE", "SELLRATE"), Decimal("0"))
        wholesale_price = _parse_decimal(_row_get(row, "wholesale_price", "WSLPRICE", "WSLRATE"), Decimal("0"))
        mrp = _parse_decimal(_row_get(row, "mrp", "MRP"), Decimal("0"))
        opening_stock = _parse_decimal(_row_get(row, "opening_stock", "OPENSTOCK", "OPENINGQTY"), Decimal("0"))

        barcode = str(int(code)).zfill(6) if code.isdigit() else code[:20]

        product_id = str(uuid4())
        product_batch.append(
            {
                "id": product_id,
                "code": code[:40],
                "barcode": barcode[:20],
                "name": name,
                "unit": unit,
                "hsn_code": hsn,
                "item_type": "goods",
                "purchase_price": float(purchase_price),
                "sale_price": float(sale_price),
                "wholesale_price": float(wholesale_price),
                "mrp": float(mrp),
                "opening_stock": float(opening_stock),
                "current_stock": float(opening_stock),
                "created_at": now_dt,
            }
        )
        imported += 1

        if len(product_batch) >= batch_size:
            await flush_batch()
            pct = pct_start + int(((pct_end - pct_start) * idx) / max(total, 1))
            await _emit(
                progress,
                percent=pct,
                message=f"Product Master: {idx:,} / {total:,} ({imported:,} imported, {skipped:,} skipped)",
            )

    await flush_batch()
    done_msg = f"Product Master done: {imported:,} imported, {skipped:,} skipped (source {total:,})."
    await _emit(progress, percent=pct_end, message=done_msg, log_line=done_msg)
    return {"source_rows": total, "imported": imported, "skipped": skipped}


def _clean_code(value: Any) -> str:
    """Turn a product code value into a clean string code."""
    s = str(value or "").strip()
    if not s:
        return ""
    try:
        d = Decimal(s)
        if d == d.to_integral_value():
            return str(int(d))
    except InvalidOperation:
        pass
    return s


async def run_mdb_migration(
    *,
    mdb_path: str,
    mdb_password: str,
    selected_keys: list[str],
    replace_existing: bool,
    dry_run: bool,
    app_session: AsyncSession,
    progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    ordered = [k for k in MIGRATE_ORDER if k in set(selected_keys)]
    if not ordered:
        raise ValueError("Select at least one table to migrate (cmaster/products).")

    await _emit(
        progress,
        percent=3,
        message="Inspecting MDB tables…",
        log_line=f"Opening MDB: {os.path.basename(mdb_path)} ({'DRY RUN' if dry_run else 'LIVE'})",
    )
    info = await asyncio.to_thread(inspect_mdb_sync, mdb_path, mdb_password)
    available = {t.upper(): t for t in (info.get("tables") or [])}

    queries: dict[str, str] = {}
    if "cmaster" in ordered:
        tbl = available.get("CMASTER")
        if not tbl:
            raise ValueError("Table CMASTER was not found in the selected MDB file.")
        queries["cmaster"] = f"SELECT * FROM [{tbl}]"

    tmp_dir = tempfile.mkdtemp(prefix="generp_mdb_export_")
    try:
        await _emit(
            progress,
            percent=8,
            message="Extracting rows from MDB…",
            log_line=f"Extracting CMASTER via {info.get('driver')}…",
        )
        csv_files = await asyncio.to_thread(
            export_mdb_tables_to_csv_sync,
            mdb_path,
            mdb_password,
            queries,
            tmp_dir,
        )

        results: dict[str, Any] = {}
        if "cmaster" in ordered:
            results["cmaster"] = await _migrate_products_from_csv(
                app_session,
                csv_files["cmaster"],
                replace_existing=replace_existing,
                dry_run=dry_run,
                progress=progress,
                pct_start=15,
                pct_end=98,
            )

        summary_msg = "MDB dry run completed." if dry_run else "MDB migration completed successfully."
        _update_job(
            percent=100,
            message=summary_msg,
            log_line=summary_msg,
            done=True,
            running=False,
            summary=results,
        )
        if progress is not None:
            await progress({"type": "complete", "percent": 100, "message": summary_msg, "results": results})
        return {"ok": True, "dry_run": dry_run, "message": summary_msg, "results": results}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
