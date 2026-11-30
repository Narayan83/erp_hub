"""Organisation name shown in the sidebar, read from each product's settings.

`core.company_profile` is one shared row. A hospital letterhead copied into
that row must not become the name of GenERP, Lodge, Kramcop, or Contract
Farming. Each product keeps the name saved from its own settings screen.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from erp_core.product_config import get_product_name, load_product_config

# Display names seeded before a user types their own settings name.
_STOCK_NAMES = {
    "hospital": "Hospital ERP",
    "generp": "GenERP",
    "lodge": "Lodge ERP",
    "kramcop": "Kramcop",
    "contract_farming": "Contract Farming",
}


def _display_name(product: str) -> str:
    try:
        label = str(load_product_config().get("display_name") or "").strip()
    except Exception:
        label = ""
    return label or _STOCK_NAMES.get(product) or product


async def hospital_settings_name(session: AsyncSession) -> str | None:
    """Name saved in Hospital → Settings (`hospital.hospital_profile`).

    Read with SQL. Importing the hospital model package also registers IPD
    bills and the rest of that product. Those foreign keys look up
    `payment_modes` by its unqualified name, which no longer matches after
    the table is placed in the core schema.
    """
    try:
        async with session.begin_nested():
            row = (
                await session.execute(text("SELECT name FROM hospital.hospital_profile LIMIT 1"))
            ).first()
    except Exception:
        return None
    if row is None:
        return None
    name = str(row[0] or "").strip()
    return name or None


def store_settings_name(row, name: str) -> None:
    """Remember the name the current product saved in its settings screen."""
    product = get_product_name()
    cleaned = str(name or "").strip()
    if not cleaned:
        return
    extra = dict(getattr(row, "extra", None) or {})
    names = dict(extra.get("product_names") or {})
    names[product] = cleaned
    extra["product_names"] = names
    extra["name_owner"] = product
    row.extra = extra
    flag_modified(row, "extra")
    row.name = cleaned


async def resolve_settings_name(session: AsyncSession, row) -> str:
    """Name for the product that is running now."""
    product = get_product_name()
    display = _display_name(product)
    extra = getattr(row, "extra", None) or {}
    saved = str((extra.get("product_names") or {}).get(product) or "").strip()
    if saved:
        return saved

    if product == "hospital":
        hospital = await hospital_settings_name(session)
        if hospital:
            return hospital

    shared = str(getattr(row, "name", "") or "").strip()
    owner = str(extra.get("name_owner") or "").strip()
    if owner and owner != product:
        return display
    if owner == product and shared:
        return shared

    hospital = await hospital_settings_name(session)
    if product != "hospital" and hospital and shared == hospital:
        return display
    own_stock = _STOCK_NAMES.get(product)
    if shared and shared in _STOCK_NAMES.values() and shared != own_stock:
        return display
    return shared or display
