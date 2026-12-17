"""Direct final bill, bill search/modify helpers, collection reports."""
from __future__ import annotations

from datetime import date, datetime, time, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from modules.lodge.models import (
    ROOM_STATUS_OCCUPIED,
    STAY_STATUS_OPEN,
    ExtraBed,
    FoodBill,
    Guest,
    Room,
    Stay,
    StayRoom,
)
from modules.lodge.services.lodge import (
    _money,
    compute_final_bill,
    finalize_bill,
    get_or_create_guest,
    next_doc_number,
)


async def create_direct_stay(
    session: AsyncSession,
    *,
    mobile: str,
    name: str | None,
    address: str | None,
    arrival_date: date,
    rooms: list[dict],
    food_items: list[dict] | None = None,
    extra_beds: list[dict] | None = None,
) -> Stay:
    """Walk-in / direct bill stay — rooms may be vacant or just billed without occupying."""
    guest = await get_or_create_guest(session, mobile, name=name, address=address)
    stay_number = await next_doc_number(session, "ST", Stay, "stay_number")
    stay = Stay(
        stay_number=stay_number,
        guest_id=guest.id,
        arrival_date=arrival_date,
        number_of_guests=1,
        number_of_adults=1,
        number_of_children=0,
        status=STAY_STATUS_OPEN,
        is_direct=True,
    )
    session.add(stay)
    await session.flush()

    for item in rooms:
        room_id = item["room_id"]
        room = await session.get(Room, room_id, options=[selectinload(Room.room_type)])
        if not room:
            raise ValueError("Room not found")
        tariff = item.get("tariff")
        is_ac = bool(item.get("is_ac", False))
        if tariff is None:
            rt = room.room_type
            if rt:
                ac_rate = float(getattr(rt, "ac_tariff", 0) or 0)
                non_ac = float(rt.base_tariff or 0)
                tariff = ac_rate if is_ac and ac_rate > 0 else non_ac
            else:
                tariff = 0
        from_d = item.get("from_date") or arrival_date
        to_d = item.get("to_date")
        session.add(
            StayRoom(
                stay_id=stay.id,
                room_id=room.id,
                from_date=from_d if isinstance(from_d, date) else date.fromisoformat(str(from_d)),
                to_date=date.fromisoformat(str(to_d)) if to_d else None,
                tariff=_money(tariff),
                is_ac=is_ac,
                is_active=True,
                allocation_type="direct",
            )
        )
        # Occupy only if currently vacant
        if room.status != ROOM_STATUS_OCCUPIED:
            room.status = ROOM_STATUS_OCCUPIED

    for f in food_items or []:
        amt = float(f.get("amount") or 0)
        apply_gst = bool(f.get("apply_gst", False))  # direct food default: no GST
        session.add(
            FoodBill(
                stay_id=stay.id,
                bill_date=f.get("bill_date") or arrival_date,
                description=f.get("description"),
                amount=amt,
                gst_included=False,
                gst_amount=0,
                total_amount=amt,
                apply_gst=apply_gst,
            )
        )

    for e in extra_beds or []:
        qty = int(e.get("quantity") or 1)
        rate = float(e.get("rate") or 0)
        session.add(
            ExtraBed(
                stay_id=stay.id,
                room_id=e.get("room_id"),
                entry_date=e.get("entry_date") or arrival_date,
                quantity=qty,
                rate=rate,
                amount=_money(qty * rate),
                remarks=e.get("remarks"),
            )
        )

    await session.flush()
    return stay


async def search_bills(
    session: AsyncSession,
    *,
    q: str | None = None,
    bill_number: str | None = None,
    mobile: str | None = None,
    name: str | None = None,
    limit: int = 50,
) -> list[Stay]:
    stmt = (
        select(Stay)
        .join(Guest, Guest.id == Stay.guest_id)
        .options(selectinload(Stay.guest))
        .where(Stay.final_bill_done.is_(True))
        .order_by(Stay.checkout_date.desc().nullslast(), Stay.created_at.desc())
        .limit(limit)
    )
    if bill_number:
        stmt = stmt.where(Stay.bill_number.ilike(f"%{bill_number.strip()}%"))
    if mobile:
        stmt = stmt.where(Guest.mobile.ilike(f"%{mobile.strip()}%"))
    if name:
        stmt = stmt.where(Guest.name.ilike(f"%{name.strip()}%"))
    if q and not any([bill_number, mobile, name]):
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Stay.bill_number.ilike(term),
                Stay.stay_number.ilike(term),
                Guest.mobile.ilike(term),
                Guest.name.ilike(term),
            )
        )
    return list((await session.execute(stmt)).scalars().all())


async def daily_collection_report(session: AsyncSession, day: date) -> dict:
    from modules.lodge.models import StayAdvance

    start = datetime.combine(day, time.min).replace(tzinfo=timezone.utc)
    end = datetime.combine(day, time.max).replace(tzinfo=timezone.utc)
    advances = (
        await session.execute(
            select(StayAdvance)
            .options(selectinload(StayAdvance.stay).selectinload(Stay.guest))
            .where(StayAdvance.collected_at >= start, StayAdvance.collected_at <= end)
            .order_by(StayAdvance.collected_at)
        )
    ).scalars().all()

    bills = (
        await session.execute(
            select(Stay)
            .options(selectinload(Stay.guest))
            .where(Stay.checkout_date == day, Stay.final_bill_done.is_(True))
            .order_by(Stay.bill_number)
        )
    ).scalars().all()

    adv_total = _money(sum(float(a.amount or 0) for a in advances))
    bill_total = _money(sum(float(b.total_amount or 0) for b in bills))
    bill_balance = _money(sum(float(b.balance_amount or 0) for b in bills))
    gst_total = _money(sum(float(b.gst_amount or 0) for b in bills))

    return {
        "date": str(day),
        "advance_total": adv_total,
        "bill_total": bill_total,
        "balance_collected": bill_balance,
        "gst_total": gst_total,
        "advances": [
            {
                "receipt_number": a.receipt_number,
                "amount": float(a.amount),
                "stay_number": a.stay.stay_number if a.stay else None,
                "guest": a.stay.guest.name if a.stay and a.stay.guest else None,
                "mobile": a.stay.guest.mobile if a.stay and a.stay.guest else None,
                "collected_at": a.collected_at.isoformat() if a.collected_at else None,
            }
            for a in advances
        ],
        "bills": [
            {
                "bill_number": b.bill_number,
                "stay_number": b.stay_number,
                "guest": b.guest.name if b.guest else None,
                "mobile": b.guest.mobile if b.guest else None,
                "total_amount": float(b.total_amount or 0),
                "gst_amount": float(b.gst_amount or 0),
                "advance_total": float(b.advance_total or 0),
                "balance_amount": float(b.balance_amount or 0),
            }
            for b in bills
        ],
    }


async def gst_details_report(session: AsyncSession, date_from: date, date_to: date) -> dict:
    bills = (
        await session.execute(
            select(Stay)
            .options(selectinload(Stay.guest))
            .where(
                Stay.final_bill_done.is_(True),
                Stay.checkout_date >= date_from,
                Stay.checkout_date <= date_to,
            )
            .order_by(Stay.checkout_date, Stay.bill_number)
        )
    ).scalars().all()
    rows = []
    tot_taxable = 0.0
    tot_gst = 0.0
    for b in bills:
        taxable = _money(
            float(b.room_charges or 0)
            + float(b.extra_bed_charges or 0)
            + float(b.food_charges or 0)
            + float(b.party_hall_charges or 0)
        )
        gst = _money(b.gst_amount)
        tot_taxable += taxable
        tot_gst += gst
        rows.append(
            {
                "date": str(b.checkout_date) if b.checkout_date else None,
                "bill_number": b.bill_number,
                "guest": b.guest.name if b.guest else None,
                "mobile": b.guest.mobile if b.guest else None,
                "taxable": taxable,
                "gst": gst,
                "total": float(b.total_amount or 0),
            }
        )
    return {
        "date_from": str(date_from),
        "date_to": str(date_to),
        "taxable_total": _money(tot_taxable),
        "gst_total": _money(tot_gst),
        "rows": rows,
    }


async def room_collection_report(session: AsyncSession, date_from: date, date_to: date) -> dict:
    """Room-wise collection from closed stay_rooms overlapping period."""
    srs = (
        await session.execute(
            select(StayRoom)
            .join(Stay, Stay.id == StayRoom.stay_id)
            .options(selectinload(StayRoom.room), selectinload(StayRoom.stay))
            .where(
                Stay.final_bill_done.is_(True),
                Stay.checkout_date >= date_from,
                Stay.checkout_date <= date_to,
            )
        )
    ).scalars().all()

    by_room: dict[str, dict] = {}
    for sr in srs:
        rno = sr.room.room_number if sr.room else "?"
        if sr.to_date and sr.from_date:
            nights = max((sr.to_date - sr.from_date).days, 1)
        else:
            nights = 1
        amt = _money(float(sr.tariff) * nights)
        bucket = by_room.setdefault(
            rno, {"room_number": rno, "nights": 0, "amount": 0.0, "bills": 0}
        )
        bucket["nights"] += nights
        bucket["amount"] = _money(bucket["amount"] + amt)
        bucket["bills"] += 1

    rows = sorted(by_room.values(), key=lambda x: x["room_number"])
    return {
        "date_from": str(date_from),
        "date_to": str(date_to),
        "rows": rows,
        "total_amount": _money(sum(r["amount"] for r in rows)),
    }


async def daywise_collection_report(session: AsyncSession, date_from: date, date_to: date) -> dict:
    bills = (
        await session.execute(
            select(
                Stay.checkout_date,
                func.count(Stay.id),
                func.coalesce(func.sum(Stay.total_amount), 0),
                func.coalesce(func.sum(Stay.gst_amount), 0),
                func.coalesce(func.sum(Stay.advance_total), 0),
                func.coalesce(func.sum(Stay.balance_amount), 0),
            )
            .where(
                Stay.final_bill_done.is_(True),
                Stay.checkout_date >= date_from,
                Stay.checkout_date <= date_to,
            )
            .group_by(Stay.checkout_date)
            .order_by(Stay.checkout_date)
        )
    ).all()
    rows = [
        {
            "date": str(d),
            "bills": int(cnt),
            "total_amount": _money(tot),
            "gst_amount": _money(gst),
            "advance_total": _money(adv),
            "balance_amount": _money(bal),
        }
        for d, cnt, tot, gst, adv, bal in bills
        if d is not None
    ]
    return {
        "date_from": str(date_from),
        "date_to": str(date_to),
        "rows": rows,
        "total_amount": _money(sum(r["total_amount"] for r in rows)),
        "gst_total": _money(sum(r["gst_amount"] for r in rows)),
    }