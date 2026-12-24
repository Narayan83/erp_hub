"""Lodge-specific domain seed: room types, GST slabs, lodge settings, party halls."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.lodge.models import (
    GstSlab,
    LodgeSettings,
    PartyHall,
    Product,
    RoomType,
)


async def seed_lodge_domain(session: AsyncSession) -> None:
    # Room types
    room_types = [
        {"code": "STD", "name": "Standard Non-AC", "base_tariff": 800, "ac_tariff": 1200, "sort_order": 1},
        {"code": "DLX", "name": "Deluxe Non-AC", "base_tariff": 1200, "ac_tariff": 1800, "sort_order": 2},
        {"code": "SUT", "name": "Suite Non-AC", "base_tariff": 2000, "ac_tariff": 3000, "sort_order": 3},
    ]
    for rt in room_types:
        exists = (
            await session.execute(select(RoomType).where(RoomType.code == rt["code"]))
        ).scalar_one_or_none()
        if not exists:
            session.add(RoomType(**rt))

    # GST slabs for rooms
    gst_slabs = [
        {"apply_to": "room", "min_amount": 0, "max_amount": 1000, "gst_percent": 12, "sort_order": 1},
        {"apply_to": "room", "min_amount": 1000, "max_amount": 2500, "gst_percent": 18, "sort_order": 2},
        {"apply_to": "room", "min_amount": 2500, "max_amount": 7500, "gst_percent": 18, "sort_order": 3},
        {"apply_to": "room", "min_amount": 7500, "max_amount": None, "gst_percent": 28, "sort_order": 4},
        {"apply_to": "party_hall", "min_amount": 0, "max_amount": None, "gst_percent": 18, "sort_order": 1},
    ]
    for slab in gst_slabs:
        exists = (
            await session.execute(
                select(GstSlab).where(
                    GstSlab.apply_to == slab["apply_to"],
                    GstSlab.min_amount == slab["min_amount"],
                )
            )
        ).scalar_one_or_none()
        if not exists:
            session.add(GstSlab(**slab))

    # Lodge settings
    settings = (
        await session.execute(select(LodgeSettings).where(LodgeSettings.code == "MAIN"))
    ).scalar_one_or_none()
    if not settings:
        session.add(LodgeSettings(code="MAIN"))

    # Party halls
    halls = [
        {"code": "HALL1", "name": "Banquet Hall A", "base_tariff": 15000, "capacity": 100},
        {"code": "HALL2", "name": "Banquet Hall B", "base_tariff": 10000, "capacity": 60},
    ]
    for h in halls:
        exists = (
            await session.execute(select(PartyHall).where(PartyHall.code == h["code"]))
        ).scalar_one_or_none()
        if not exists:
            session.add(PartyHall(**h))

    # Default sellable products
    products = [
        {"code": "MINI001", "name": "Mineral Water 1L", "hsn_code": "2201", "rate": 20, "gst_percent": 12, "sort_order": 1},
        {"code": "MINI002", "name": "Soft Drink", "hsn_code": "2202", "rate": 40, "gst_percent": 18, "sort_order": 2},
        {"code": "MINI003", "name": "Packaged Snacks", "hsn_code": "2106", "rate": 60, "gst_percent": 18, "sort_order": 3},
        {"code": "AMEN001", "name": "Toothbrush + Paste", "hsn_code": "3307", "rate": 30, "gst_percent": 18, "sort_order": 4},
        {"code": "AMEN002", "name": "Laundry Bag", "hsn_code": "6307", "rate": 100, "gst_percent": 12, "sort_order": 5},
    ]
    for p in products:
        exists = (
            await session.execute(select(Product).where(Product.code == p["code"]))
        ).scalar_one_or_none()
        if not exists:
            session.add(Product(**p))

    await session.flush()