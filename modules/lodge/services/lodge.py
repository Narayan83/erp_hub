"""Business logic for lodge check-in, billing, room ops."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from modules.lodge.models import (
    BOOKING_STATUS_BOOKED,
    ROOM_STATUS_CLEANING,
    ROOM_STATUS_MAINTENANCE,
    ROOM_STATUS_OCCUPIED,
    ROOM_STATUS_VACANT,
    STAY_STATUS_CLOSED,
    STAY_STATUS_OPEN,
    ExtraBed,
    FoodBill,
    Guest,
    GstSlab,
    LodgeSettings,
    PartyHall,
    PartyHallBooking,
    Room,
    RoomBooking,
    Stay,
    StayAdvance,
    StayRoom,
)
from modules.lodge.schemas.lodge import CheckInRequest, FinalBillRoomLineIn
from modules.lodge.services.cashbook_posting import CashbookPostingService
from modules.lodge.services.company_print import company_header_css, company_header_html, company_to_dict, get_company


def _money(v: float | Decimal | None) -> float:
    return float(round(float(v or 0), 2))


def split_gst(amount: float, pct: float, *, inclusive: bool) -> tuple[float, float, float]:
    """Split amount into (taxable, gst, total).

    inclusive=True  → amount already includes GST; extract tax; total stays amount.
    inclusive=False → amount is taxable base; add GST on top.
    """
    gross = _money(amount)
    rate = float(pct or 0)
    if rate <= 0 or gross == 0:
        return gross, 0.0, gross
    if inclusive:
        taxable = _money(gross * 100.0 / (100.0 + rate))
        gst = _money(gross - taxable)
        return taxable, gst, gross
    gst = _money(gross * rate / 100.0)
    return gross, gst, _money(gross + gst)


async def next_doc_number(session: AsyncSession, prefix: str, model, field: str) -> str:
    """Simple sequential doc number: PREFIX-YYYYMMDD-0001."""
    today = date.today().strftime("%Y%m%d")
    like = f"{prefix}-{today}-%"
    result = await session.execute(
        select(func.count()).select_from(model).where(getattr(model, field).like(like))
    )
    seq = int(result.scalar() or 0) + 1
    return f"{prefix}-{today}-{seq:04d}"


async def get_or_create_settings(session: AsyncSession) -> LodgeSettings:
    row = (
        await session.execute(select(LodgeSettings).where(LodgeSettings.code == "MAIN"))
    ).scalar_one_or_none()
    if row:
        return row
    row = LodgeSettings(code="MAIN")
    session.add(row)
    await session.flush()
    return row


async def get_or_create_guest(
    session: AsyncSession,
    mobile: str,
    *,
    name: str | None = None,
    address: str | None = None,
    id_card_number: str | None = None,
    email: str | None = None,
) -> Guest:
    mobile = mobile.strip()
    guest = (await session.execute(select(Guest).where(Guest.mobile == mobile))).scalar_one_or_none()
    if guest:
        if name:
            guest.name = name
        if address is not None:
            guest.address = address
        if id_card_number is not None:
            guest.id_card_number = id_card_number
        if email is not None:
            guest.email = email
        return guest
    guest = Guest(
        mobile=mobile,
        name=name,
        address=address,
        id_card_number=id_card_number,
        email=email,
    )
    session.add(guest)
    await session.flush()
    return guest


async def resolve_gst_percent(session: AsyncSession, amount: float, apply_to: str = "room") -> float:
    slabs = (
        (
            await session.execute(
                select(GstSlab)
                .where(GstSlab.apply_to == apply_to, GstSlab.is_active.is_(True))
                .order_by(GstSlab.min_amount.asc())
            )
        )
        .scalars()
        .all()
    )
    for slab in slabs:
        lo = float(slab.min_amount or 0)
        hi = float(slab.max_amount) if slab.max_amount is not None else None
        if amount >= lo and (hi is None or amount <= hi):
            return float(slab.gst_percent or 0)
    return 0.0


def nights_between(from_d: date, to_d: date | None, default_to: date) -> int:
    end = to_d or default_to
    if end < from_d:
        return 0
    n = (end - from_d).days
    return max(n, 1)  # minimum 1 night


def charge_units(
    from_d: date,
    to_d: date | None,
    default_to: date,
    *,
    from_time: time | None = None,
    to_time: time | None = None,
    billing_cycle: str = "24h",
) -> float:
    """Billing units: calendar nights (24h) or 12-hour blocks from check-in time."""
    cycle = (billing_cycle or "24h").lower().strip()
    if cycle.startswith("12"):
        import math

        start = datetime.combine(from_d, from_time or time(0, 0))
        end_d = to_d or default_to
        end = datetime.combine(end_d, to_time or datetime.now().time().replace(second=0, microsecond=0))
        if end <= start:
            return 1.0
        hours = (end - start).total_seconds() / 3600.0
        return float(max(math.ceil(hours / 12.0), 1))
    return float(nights_between(from_d, to_d, default_to))


async def perform_check_in(
    session: AsyncSession,
    data: CheckInRequest,
    *,
    collected_by: str | None = None,
) -> tuple[Stay, StayAdvance | None]:
    guest = await get_or_create_guest(
        session,
        data.mobile,
        name=data.name,
        address=data.address,
        id_card_number=data.id_card_number,
        email=data.email,
    )

    room_ids = [r.room_id for r in data.rooms]
    rooms = (
        (await session.execute(select(Room).where(Room.id.in_(room_ids)).options(selectinload(Room.room_type))))
        .scalars()
        .all()
    )
    room_map = {r.id: r for r in rooms}
    if len(room_map) != len(set(room_ids)):
        raise ValueError("One or more rooms not found")

    booking: RoomBooking | None = None
    if data.booking_id:
        booking = (
            await session.execute(
                select(RoomBooking)
                .where(RoomBooking.id == data.booking_id)
                .options(
                    selectinload(RoomBooking.rooms),
                    selectinload(RoomBooking.advances),
                    selectinload(RoomBooking.guest),
                )
            )
        ).scalar_one_or_none()
        if not booking:
            raise ValueError("Booking not found")
        if booking.status != BOOKING_STATUS_BOOKED:
            raise ValueError("This booking is already closed or cancelled")

    expected_date = data.expected_checkout_date or (booking.departure_date if booking else None)
    expected_time = data.expected_checkout_time or (booking.departure_time if booking else None)

    from modules.lodge.services.room_booking import check_rooms_available, combine_dt, transfer_booking_advances_to_stay

    arrival_dt = combine_dt(data.arrival_date, data.arrival_time)
    if expected_date:
        end_dt = combine_dt(expected_date, expected_time, time(23, 59))
    else:
        end_dt = arrival_dt + timedelta(days=365)

    hits, max_co = await check_rooms_available(
        session,
        room_ids,
        arrival_dt,
        end_dt,
        exclude_booking_id=data.booking_id,
    )
    if hits:
        msg = hits[0].message
        if max_co:
            msg += f" Allowed checkout is before {max_co.strftime('%d-%b-%Y %H:%M')}."
        raise ValueError(msg)

    for r in rooms:
        if r.status == ROOM_STATUS_OCCUPIED:
            raise ValueError(f"Room {r.room_number} is already occupied")
        if not r.is_active:
            raise ValueError(f"Room {r.room_number} is inactive")

    stay_number = await next_doc_number(session, "ST", Stay, "stay_number")
    stay = Stay(
        stay_number=stay_number,
        guest_id=guest.id,
        booked_by=data.booked_by,
        email=data.email or guest.email,
        arrival_date=data.arrival_date,
        arrival_time=data.arrival_time,
        expected_checkout_date=expected_date,
        expected_checkout_time=expected_time,
        number_of_guests=data.number_of_guests,
        number_of_adults=data.number_of_adults,
        number_of_children=data.number_of_children,
        status=STAY_STATUS_OPEN,
        notes=data.notes,
    )
    session.add(stay)
    await session.flush()

    for item in data.rooms:
        room = room_map[item.room_id]
        is_ac = bool(getattr(item, "is_ac", False))
        tariff = item.tariff
        if tariff is None:
            rt = room.room_type
            if rt:
                ac_rate = float(getattr(rt, "ac_tariff", 0) or 0)
                non_ac = float(rt.base_tariff or 0)
                tariff = ac_rate if is_ac and ac_rate > 0 else non_ac
            else:
                tariff = 0
        session.add(
            StayRoom(
                stay_id=stay.id,
                room_id=room.id,
                from_date=data.arrival_date,
                tariff=_money(tariff),
                is_ac=is_ac,
                is_active=True,
                allocation_type="primary",
            )
        )
        room.status = ROOM_STATUS_OCCUPIED

    if booking:
        await transfer_booking_advances_to_stay(session, booking, stay)

    advance: StayAdvance | None = None
    if data.advance_amount and data.advance_amount > 0:
        advance = await collect_advance(
            session,
            stay.id,
            float(data.advance_amount),
            payment_mode_id=data.payment_mode_id,
            collected_by=collected_by,
            remarks="Check-in advance",
        )

    await session.flush()
    return stay, advance


async def collect_advance(
    session: AsyncSession,
    stay_id: str,
    amount: float,
    *,
    payment_mode_id: str | None = None,
    collected_by: str | None = None,
    remarks: str | None = None,
) -> StayAdvance:
    stay = await session.get(Stay, stay_id)
    if not stay:
        raise ValueError("Stay not found")
    if stay.status == STAY_STATUS_CLOSED and stay.final_bill_done:
        raise ValueError("Cannot collect advance on closed stay")

    receipt = await next_doc_number(session, "ADV", StayAdvance, "receipt_number")
    adv = StayAdvance(
        stay_id=stay_id,
        amount=_money(amount),
        payment_mode_id=payment_mode_id,
        receipt_number=receipt,
        collected_at=datetime.now(timezone.utc),
        remarks=remarks,
        collected_by=collected_by,
    )
    session.add(adv)
    stay.advance_total = _money(float(stay.advance_total or 0) + amount)
    await session.flush()

    if payment_mode_id and amount > 0:
        guest = await session.get(Guest, stay.guest_id)
        guest_label = None
        if guest:
            guest_label = f"{guest.name or guest.mobile} · {stay.stay_number}"
        collected_day = (
            adv.collected_at.astimezone(timezone.utc).date()
            if adv.collected_at
            else date.today()
        )
        await CashbookPostingService(session).post_lodge_advance(
            advance_id=adv.id,
            receipt_number=receipt,
            voucher_date=collected_day,
            payment_mode_id=payment_mode_id,
            amount=Decimal(str(amount)),
            guest_label=guest_label,
            narration=remarks or f"Lodge advance — {stay.stay_number}",
        )

    return adv


async def change_room(
    session: AsyncSession,
    stay_room_id: str,
    new_room_id: str,
    notes: str | None = None,
) -> StayRoom:
    """Room change (not shift): same period/tariff, swap physical room."""
    sr = await session.get(StayRoom, stay_room_id)
    if not sr or not sr.is_active:
        raise ValueError("Active stay room not found")
    old_room = await session.get(Room, sr.room_id)
    new_room = await session.get(Room, new_room_id)
    if not new_room:
        raise ValueError("New room not found")
    if new_room.status == ROOM_STATUS_OCCUPIED:
        raise ValueError(f"Room {new_room.room_number} is occupied")

    if old_room:
        old_room.status = ROOM_STATUS_CLEANING
    new_room.status = ROOM_STATUS_OCCUPIED
    sr.room_id = new_room.id
    sr.allocation_type = "change"
    if notes:
        sr.notes = notes
    await session.flush()
    return sr


async def shift_room(
    session: AsyncSession,
    stay_room_id: str,
    new_room_id: str,
    shift_date: date,
    new_tariff: float | None = None,
    notes: str | None = None,
) -> StayRoom:
    """Room shifting: close current segment, open new segment with possibly different tariff."""
    sr = await session.get(StayRoom, stay_room_id, options=[selectinload(StayRoom.room)])
    if not sr or not sr.is_active:
        raise ValueError("Active stay room not found")
    if shift_date < sr.from_date:
        raise ValueError("Shift date cannot be before segment start")

    new_room = await session.get(Room, new_room_id, options=[selectinload(Room.room_type)])
    if not new_room:
        raise ValueError("New room not found")
    if new_room.status == ROOM_STATUS_OCCUPIED and new_room.id != sr.room_id:
        raise ValueError(f"Room {new_room.room_number} is occupied")

    old_room = await session.get(Room, sr.room_id)
    # Close current segment day before shift (or same day if same-day)
    end = shift_date
    sr.to_date = end
    sr.is_active = False
    sr.closed_at = datetime.now(timezone.utc)
    sr.notes = (sr.notes or "") + (f" | shifted: {notes}" if notes else " | shifted")

    if old_room and old_room.id != new_room.id:
        old_room.status = ROOM_STATUS_CLEANING

    tariff = new_tariff
    if tariff is None:
        tariff = float(new_room.room_type.base_tariff if new_room.room_type else sr.tariff)

    new_sr = StayRoom(
        stay_id=sr.stay_id,
        room_id=new_room.id,
        from_date=shift_date,
        tariff=_money(tariff),
        is_active=True,
        allocation_type="shift",
        notes=notes,
    )
    session.add(new_sr)
    new_room.status = ROOM_STATUS_OCCUPIED
    await session.flush()
    return new_sr


async def close_room(
    session: AsyncSession,
    stay_room_id: str,
    close_date: date | None = None,
    notes: str | None = None,
) -> StayRoom:
    """Close one room without final bill."""
    sr = await session.get(StayRoom, stay_room_id)
    if not sr or not sr.is_active:
        raise ValueError("Active stay room not found")
    close_date = close_date or date.today()
    sr.to_date = close_date
    sr.is_active = False
    sr.closed_at = datetime.now(timezone.utc)
    if notes:
        sr.notes = notes

    room = await session.get(Room, sr.room_id)
    if room:
        room.status = ROOM_STATUS_CLEANING

    await session.flush()
    return sr


async def close_rooms(
    session: AsyncSession,
    stay_room_ids: list[str],
    close_date: date | None = None,
    notes: str | None = None,
) -> StayRoom | None:
    """Close several rooms on a stay without posting the final bill."""
    last: StayRoom | None = None
    seen: set[str] = set()
    for sid in stay_room_ids:
        if not sid or sid in seen:
            continue
        seen.add(sid)
        last = await close_room(session, sid, close_date, notes)
    if last is None:
        raise ValueError("Select at least one room to check out")
    return last


async def apply_final_bill_room_lines(
    session: AsyncSession, lines: list[FinalBillRoomLineIn] | None
) -> None:
    """Persist tariff / date edits from the final-bill grid in one save."""
    if not lines:
        return
    for line in lines:
        await update_stay_room(
            session,
            line.stay_room_id,
            tariff=line.tariff,
            from_date=line.from_date,
            to_date=line.to_date,
        )


async def compute_final_bill(
    session: AsyncSession,
    stay_id: str,
    checkout_date: date | None = None,
    *,
    gst_mode: str | None = None,
    checkout_time: time | None = None,
) -> dict:
    stay = (
        await session.execute(
            select(Stay)
            .where(Stay.id == stay_id)
            .options(
                selectinload(Stay.rooms).selectinload(StayRoom.room).selectinload(Room.room_type),
                selectinload(Stay.advances),
                selectinload(Stay.food_bills),
                selectinload(Stay.extra_beds),
                selectinload(Stay.guest),
            )
        )
    ).scalar_one_or_none()
    if not stay:
        raise ValueError("Stay not found")

    checkout = checkout_date or date.today()
    settings = await get_or_create_settings(session)
    billing_cycle = getattr(settings, "billing_cycle", None) or "24h"
    gst_inclusive = bool(getattr(settings, "gst_inclusive", True))
    checkout_tm = checkout_time or stay.checkout_time
    arrival_tm = stay.arrival_time

    room_lines: list[dict] = []
    room_charges = 0.0
    gst_on_rooms = 0.0
    gst_breakdown: list[dict] = []

    for sr in stay.rooms:
        end = sr.to_date or checkout
        bill_end = checkout if sr.is_active else end
        units = charge_units(
            sr.from_date,
            None if sr.is_active else end,
            checkout,
            from_time=arrival_tm,
            to_time=checkout_tm,
            billing_cycle=billing_cycle,
        )
        line_gross = _money(float(sr.tariff) * units)
        gst_pct = await resolve_gst_percent(session, float(sr.tariff), "room")
        taxable, line_gst, _total = split_gst(line_gross, gst_pct, inclusive=gst_inclusive)
        room_charges += taxable
        gst_on_rooms += line_gst
        room_lines.append(
            {
                "id": sr.id,
                "stay_room_id": sr.id,
                "room_id": sr.room_id,
                "room_number": sr.room.room_number if sr.room else "",
                "room_type": sr.room.room_type.name if sr.room and sr.room.room_type else "",
                "from_date": str(sr.from_date),
                "to_date": str(bill_end),
                "nights": units,
                "tariff": float(sr.tariff),
                "amount": taxable,
                "gross_amount": line_gross,
                "gst_percent": gst_pct,
                "gst_amount": line_gst,
                "allocation_type": sr.allocation_type,
                "is_active": sr.is_active,
                "is_ac": bool(getattr(sr, "is_ac", False)),
            }
        )
        if line_gst:
            gst_breakdown.append(
                {"source": f"Room {sr.room.room_number if sr.room else ''}", "gst": line_gst, "pct": gst_pct}
            )

    # Extra bed — GST from room slabs (inclusive extracts from amount)
    extra_bed_charges = 0.0
    extra_bed_gst = 0.0
    extra_bed_lines: list[dict] = []
    for e in stay.extra_beds:
        amt = _money(e.amount)
        rate = float(e.rate or 0)
        pct = await resolve_gst_percent(session, rate if rate > 0 else amt, "room")
        taxable, g, _ = split_gst(amt, pct, inclusive=gst_inclusive)
        extra_bed_charges += taxable
        extra_bed_gst += g
        extra_bed_lines.append(
            {
                "id": e.id,
                "entry_date": str(e.entry_date),
                "quantity": e.quantity,
                "rate": rate,
                "amount": taxable,
                "gross_amount": amt,
                "gst_percent": pct,
                "gst_amount": g,
                "remarks": e.remarks,
            }
        )
        if g:
            gst_breakdown.append({"source": "Extra bed", "gst": g, "pct": pct})

    # Food
    food_charges = 0.0
    food_gst = 0.0
    food_lines: list[dict] = []
    food_pct = float(settings.food_gst_percent or 0)
    for fb in stay.food_bills:
        base = float(fb.amount or 0)
        apply = bool(getattr(fb, "apply_gst", True))
        g = 0.0
        taxable = base
        if apply:
            if gst_inclusive:
                # Food amount is GST-inclusive — extract using food GST %
                taxable, g, _ = split_gst(base, food_pct, inclusive=True)
            elif settings.food_recalculate_gst:
                taxable, g, _ = split_gst(base, food_pct, inclusive=False)
            elif not fb.gst_included:
                g = _money(fb.gst_amount or 0)
                taxable = base
            else:
                # Exclusive mode + amount already includes GST → no extra add
                g = 0.0
                taxable = float(fb.total_amount or base)
                food_charges += taxable
                food_lines.append(
                    {
                        "id": fb.id,
                        "bill_date": str(fb.bill_date),
                        "description": fb.description,
                        "amount": taxable,
                        "gst_amount": 0,
                        "apply_gst": apply,
                        "total_amount": taxable,
                    }
                )
                continue
        food_charges += taxable
        food_gst += g
        food_lines.append(
            {
                "id": fb.id,
                "bill_date": str(fb.bill_date),
                "description": fb.description,
                "amount": taxable,
                "gst_amount": g,
                "apply_gst": apply,
                "total_amount": _money(taxable + g),
            }
        )
        if g:
            gst_breakdown.append({"source": "Food", "gst": g, "pct": food_pct if apply else 0})

    # Party hall linked to stay
    ph_rows = (
        (
            await session.execute(
                select(PartyHallBooking).where(
                    PartyHallBooking.stay_id == stay_id,
                    PartyHallBooking.status != "cancelled",
                )
            )
        )
        .scalars()
        .all()
    )
    party_hall_charges = 0.0
    party_gst = 0.0
    for p in ph_rows:
        g = _money(p.gst_amount)
        if gst_inclusive:
            # total_amount == inclusive tariff; taxable = total − gst
            gross = _money(p.total_amount if p.total_amount is not None else p.tariff)
            party_hall_charges += _money(gross - g)
        else:
            party_hall_charges += _money(p.tariff)
        party_gst += g

    gst_amount = _money(gst_on_rooms + extra_bed_gst + food_gst + party_gst)
    subtotal = _money(room_charges + extra_bed_charges + food_charges + party_hall_charges)
    total_amount = _money(subtotal + gst_amount)

    advance_total = _money(sum(float(a.amount or 0) for a in stay.advances))
    balance = _money(total_amount - advance_total)

    gst_mode_eff = (gst_mode or getattr(stay, "gst_mode", None) or "cgst_sgst").lower()
    if gst_mode_eff == "igst":
        cgst_amount = 0.0
        sgst_amount = 0.0
        igst_amount = gst_amount
    else:
        gst_mode_eff = "cgst_sgst"
        cgst_amount = _money(gst_amount / 2)
        sgst_amount = _money(gst_amount - cgst_amount)
        igst_amount = 0.0

    return {
        "stay_id": stay.id,
        "stay_number": stay.stay_number,
        "guest_id": stay.guest_id,
        "guest_name": stay.guest.name if stay.guest else None,
        "guest_mobile": stay.guest.mobile if stay.guest else None,
        "guest_address": stay.guest.address if stay.guest else None,
        "room_lines": room_lines,
        "extra_bed_lines": extra_bed_lines,
        "food_lines": food_lines,
        "room_charges": room_charges,
        "extra_bed_charges": extra_bed_charges,
        "extra_bed_gst": extra_bed_gst,
        "food_charges": food_charges,
        "food_gst": food_gst,
        "party_hall_charges": party_hall_charges,
        "gst_amount": gst_amount,
        "cgst_amount": cgst_amount,
        "sgst_amount": sgst_amount,
        "igst_amount": igst_amount,
        "gst_mode": gst_mode_eff,
        "billing_cycle": billing_cycle,
        "gst_inclusive": gst_inclusive,
        "subtotal": subtotal,
        "total_amount": total_amount,
        "advance_total": advance_total,
        "balance_amount": balance,
        "gst_breakdown": gst_breakdown,
        "checkout_date": checkout,
        "checkout_time": stay.checkout_time.strftime("%H:%M") if stay.checkout_time else None,
        "bill_number": stay.bill_number,
        "final_bill_done": stay.final_bill_done,
        "is_direct": bool(getattr(stay, "is_direct", False)),
        "stay": stay,
        "settings": settings,
        "company": company_to_dict(await get_company(session)),
    }


async def update_stay_room(
    session: AsyncSession,
    stay_room_id: str,
    *,
    tariff: float | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> StayRoom:
    sr = await session.get(StayRoom, stay_room_id, options=[selectinload(StayRoom.room)])
    if not sr:
        raise ValueError("Stay room not found")
    if tariff is not None:
        sr.tariff = _money(tariff)
    if from_date is not None:
        sr.from_date = from_date
    if to_date is not None:
        sr.to_date = to_date
    await session.flush()
    return sr


async def add_room_to_stay(
    session: AsyncSession,
    stay_id: str,
    room_id: str,
    *,
    tariff: float | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> StayRoom:
    stay = await session.get(Stay, stay_id)
    if not stay:
        raise ValueError("Stay not found")
    room = await session.get(Room, room_id, options=[selectinload(Room.room_type)])
    if not room:
        raise ValueError("Room not found")
    rate = tariff if tariff is not None else float(room.room_type.base_tariff if room.room_type else 0)
    start = from_date or stay.arrival_date or date.today()
    sr = StayRoom(
        stay_id=stay.id,
        room_id=room.id,
        from_date=start,
        to_date=to_date,
        tariff=_money(rate),
        is_active=not stay.final_bill_done,
        allocation_type="direct" if getattr(stay, "is_direct", False) else "checkin",
    )
    session.add(sr)
    if not stay.final_bill_done and room.status != ROOM_STATUS_OCCUPIED:
        room.status = ROOM_STATUS_OCCUPIED
    await session.flush()
    return sr


async def recompute_closed_bill(
    session: AsyncSession,
    stay_id: str,
    checkout_date: date | None = None,
    *,
    guest_name: str | None = None,
    guest_address: str | None = None,
    checkout_time: time | None = None,
    gst_mode: str | None = None,
    room_lines: list[FinalBillRoomLineIn] | None = None,
) -> Stay:
    """Update totals on an already-finalized bill after grid edits."""
    await apply_final_bill_room_lines(session, room_lines)
    if gst_mode:
        mode = gst_mode.lower().strip()
        if mode not in ("cgst_sgst", "igst"):
            raise ValueError("gst_mode must be cgst_sgst or igst")
        stay0 = await session.get(Stay, stay_id)
        if stay0:
            stay0.gst_mode = mode
            await session.flush()
    preview = await compute_final_bill(session, stay_id, checkout_date)
    stay: Stay = preview["stay"]
    if not stay.final_bill_done:
        raise ValueError("Bill is not finalized yet — use Finalize bill")
    if stay.guest:
        if guest_name is not None:
            stay.guest.name = guest_name
        if guest_address is not None:
            stay.guest.address = guest_address
    if checkout_time is not None:
        stay.checkout_time = checkout_time
    checkout: date = preview["checkout_date"]
    stay.checkout_date = checkout
    stay.gst_mode = preview.get("gst_mode") or stay.gst_mode or "cgst_sgst"
    stay.room_charges = preview["room_charges"]
    stay.extra_bed_charges = preview["extra_bed_charges"]
    stay.food_charges = preview["food_charges"]
    stay.party_hall_charges = preview["party_hall_charges"]
    stay.gst_amount = preview["gst_amount"]
    stay.total_amount = preview["total_amount"]
    stay.advance_total = preview["advance_total"]
    stay.balance_amount = preview["balance_amount"]
    await session.flush()
    return stay


async def finalize_bill(
    session: AsyncSession,
    stay_id: str,
    checkout_date: date | None = None,
    *,
    guest_name: str | None = None,
    guest_address: str | None = None,
    checkout_time: time | None = None,
    gst_mode: str | None = None,
    room_lines: list[FinalBillRoomLineIn] | None = None,
) -> Stay:
    if checkout_time is None:
        raise ValueError("Checkout time is required")
    await apply_final_bill_room_lines(session, room_lines)
    if gst_mode:
        mode = gst_mode.lower().strip()
        if mode not in ("cgst_sgst", "igst"):
            raise ValueError("gst_mode must be cgst_sgst or igst")
        stay_pre = await session.get(Stay, stay_id)
        if stay_pre:
            stay_pre.gst_mode = mode
            await session.flush()
    preview = await compute_final_bill(session, stay_id, checkout_date)
    stay: Stay = preview["stay"]
    if stay.final_bill_done:
        raise ValueError("Bill already finalized — use bill modification")
    if stay.guest:
        if guest_name is not None:
            stay.guest.name = guest_name
        if guest_address is not None:
            stay.guest.address = guest_address
    checkout: date = preview["checkout_date"]
    stay.checkout_time = checkout_time
    stay.gst_mode = preview.get("gst_mode") or "cgst_sgst"

    for sr in stay.rooms:
        if sr.is_active:
            sr.to_date = checkout
            sr.is_active = False
            sr.closed_at = datetime.now(timezone.utc)
            room = await session.get(Room, sr.room_id)
            if room:
                room.status = ROOM_STATUS_CLEANING

    bill_no = await next_doc_number(session, "BILL", Stay, "bill_number")
    stay.bill_number = bill_no
    stay.room_charges = preview["room_charges"]
    stay.extra_bed_charges = preview["extra_bed_charges"]
    stay.food_charges = preview["food_charges"]
    stay.party_hall_charges = preview["party_hall_charges"]
    stay.gst_amount = preview["gst_amount"]
    stay.total_amount = preview["total_amount"]
    stay.advance_total = preview["advance_total"]
    stay.balance_amount = preview["balance_amount"]
    stay.final_bill_done = True
    stay.status = STAY_STATUS_CLOSED
    stay.checkout_date = checkout
    await session.flush()
    return stay


async def build_receipt_html(
    session: AsyncSession,
    *,
    title: str,
    receipt_number: str,
    guest_name: str | None,
    mobile: str | None,
    amount: float,
    stay_number: str | None = None,
    remarks: str | None = None,
    collected_at: datetime | None = None,
    gst_amount: float = 0,
    guest_address: str | None = None,
    gst_inclusive: bool = True,
) -> str:
    company = await get_company(session)
    header = company_header_html(company)
    when = (collected_at or datetime.now()).strftime("%d-%m-%Y %H:%M")
    gst = _money(gst_amount)
    # Inclusive: cash collected already includes GST; exclusive: show amount + GST
    total = _money(float(amount)) if gst_inclusive else _money(float(amount) + gst)
    taxable_disp = _money(float(amount) - gst) if gst_inclusive and gst else _money(amount)
    addr_row = (
        f"<tr><td>Address</td><td style='white-space:pre-wrap'>{guest_address}</td></tr>"
        if guest_address
        else ""
    )
    gst_note = " (incl.)" if gst_inclusive else ""
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"/><title>{title}</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;padding:24px;color:#111;font-size:13px}}
{company_header_css()}
h2{{font-size:16px;margin:16px 0 8px}}
table{{width:100%;border-collapse:collapse;margin-top:12px}}
td,th{{padding:6px 8px;border-bottom:1px solid #eee;text-align:left}}
th{{background:#f8fafc;font-size:12px}}
.amt{{font-weight:700}}
.num{{text-align:right}}
@media print{{button{{display:none}}}}
</style></head><body>
{header}
<h2>{title}</h2>
<table>
<tr><td>Receipt No</td><td><b>{receipt_number}</b></td></tr>
<tr><td>Date</td><td>{when}</td></tr>
{"<tr><td>Stay No</td><td>" + stay_number + "</td></tr>" if stay_number else ""}
<tr><td>Guest</td><td>{guest_name or "-"}</td></tr>
<tr><td>Mobile</td><td>{mobile or "-"}</td></tr>
{addr_row}
</table>
<table style="margin-top:16px">
<thead><tr><th>Particulars</th><th class="num">Amount</th><th class="num">GST{gst_note}</th><th class="num">Total</th></tr></thead>
<tbody>
<tr>
  <td>Advance collected{(" — " + remarks) if remarks else ""}</td>
  <td class="num">₹ {taxable_disp:.2f}</td>
  <td class="num">₹ {gst:.2f}</td>
  <td class="num amt">₹ {total:.2f}</td>
</tr>
</tbody>
</table>
<p style="margin-top:24px;font-size:12px;color:#666">Thank you</p>
</body></html>"""


async def estimate_room_gst_for_tariffs(session: AsyncSession, tariffs: list[float]) -> float:
    """GST portion for one night of each tariff (advance receipt). Honours inclusive setting."""
    settings = await get_or_create_settings(session)
    inclusive = bool(getattr(settings, "gst_inclusive", True))
    total = 0.0
    for t in tariffs:
        pct = await resolve_gst_percent(session, float(t), "room")
        _, gst, _ = split_gst(float(t), pct, inclusive=inclusive)
        total += gst
    return _money(total)


async def estimate_gst_in_amount(session: AsyncSession, amount: float, tariffs: list[float]) -> float:
    """GST contained in / on an advance amount, using GST % from the first room tariff."""
    if amount <= 0:
        return 0.0
    settings = await get_or_create_settings(session)
    inclusive = bool(getattr(settings, "gst_inclusive", True))
    pct = 0.0
    if tariffs:
        pct = await resolve_gst_percent(session, float(tariffs[0]), "room")
    _, gst, _ = split_gst(float(amount), pct, inclusive=inclusive)
    return gst


async def room_dashboard_stats(session: AsyncSession) -> dict:
    rooms = (await session.execute(select(Room).where(Room.is_active.is_(True)))).scalars().all()
    total = len(rooms)
    counts = {ROOM_STATUS_VACANT: 0, ROOM_STATUS_OCCUPIED: 0, ROOM_STATUS_CLEANING: 0, "maintenance": 0}
    for r in rooms:
        counts[r.status] = counts.get(r.status, 0) + 1

    today = date.today()
    today_checkins = (
        await session.execute(select(func.count()).select_from(Stay).where(Stay.arrival_date == today))
    ).scalar() or 0
    today_checkouts = (
        await session.execute(
            select(func.count()).select_from(Stay).where(Stay.checkout_date == today, Stay.final_bill_done.is_(True))
        )
    ).scalar() or 0
    open_stays = (
        await session.execute(select(func.count()).select_from(Stay).where(Stay.status == STAY_STATUS_OPEN))
    ).scalar() or 0

    start = datetime.combine(today, time.min).replace(tzinfo=timezone.utc)
    end = datetime.combine(today, time.max).replace(tzinfo=timezone.utc)
    coll = (
        await session.execute(
            select(func.coalesce(func.sum(StayAdvance.amount), 0)).where(
                StayAdvance.collected_at >= start,
                StayAdvance.collected_at <= end,
            )
        )
    ).scalar() or 0

    occ = (counts.get(ROOM_STATUS_OCCUPIED, 0) / total * 100) if total else 0
    return {
        "total": total,
        "vacant": counts.get(ROOM_STATUS_VACANT, 0),
        "occupied": counts.get(ROOM_STATUS_OCCUPIED, 0),
        "cleaning": counts.get(ROOM_STATUS_CLEANING, 0),
        "maintenance": counts.get("maintenance", 0),
        "today_checkins": int(today_checkins),
        "today_checkouts": int(today_checkouts),
        "today_collection": _money(coll),
        "open_stays": int(open_stays),
        "occupancy_pct": round(occ, 1),
    }


def _esc(s: str | None) -> str:
    if not s:
        return ""
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


async def build_receipt_html(
    session: AsyncSession,
    *,
    title: str,
    receipt_number: str,
    guest_name: str | None,
    mobile: str | None,
    amount: float,
    stay_number: str | None = None,
    remarks: str | None = None,
    collected_at: datetime | None = None,
    gst_amount: float = 0.0,
    guest_address: str | None = None,
    gst_inclusive: bool = True,
) -> str:
    from modules.lodge.services.company_print import get_company, company_header_html, company_header_css, company_address_lines

    company = await get_company(session)
    header_html = company_header_html(company)
    css = company_header_css()

    taxable = amount - gst_amount if gst_inclusive else amount
    gst_display = gst_amount if gst_inclusive else gst_amount
    total_display = amount if gst_inclusive else amount + gst_amount

    lines = []
    if guest_name:
        lines.append(f"<div class='r-line'><b>Guest:</b> {_esc(guest_name)}</div>")
    if mobile:
        lines.append(f"<div class='r-line'><b>Mobile:</b> {_esc(mobile)}</div>")
    if guest_address:
        lines.append(f"<div class='r-line'><b>Address:</b> {_esc(guest_address)}</div>")
    if stay_number:
        lines.append(f"<div class='r-line'><b>Stay:</b> {_esc(stay_number)}</div>")
    if receipt_number:
        lines.append(f"<div class='r-line'><b>Receipt:</b> {_esc(receipt_number)}</div>")
    if collected_at:
        dt_str = collected_at.strftime("%Y-%m-%d %H:%M")
        lines.append(f"<div class='r-line'><b>Date:</b> {_esc(dt_str)}</div>")

    lines.append("<div class='r-line'><hr style='margin:6px 0; border-top:1px dashed #999'></div>")

    lines.append(f"<div class='r-line'><b>Taxable:</b> {taxable:,.2f}</div>")
    if gst_display > 0:
        lines.append(f"<div class='r-line'><b>GST:</b> {gst_display:,.2f}</div>")
    lines.append(f"<div class='r-line'><b>Total:</b> <span style='font-size:1.2em;font-weight:bold'>{total_display:,.2f}</span></div>")

    if remarks:
        lines.append(f"<div class='r-line'><b>Remarks:</b> {_esc(remarks)}</div>")

    body = "".join(lines)

    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
{css}
body {{ font-family: Arial, sans-serif; font-size: 12px; margin: 20px; }}
.r-title {{ text-align: center; font-size: 18px; font-weight: 800; margin-bottom: 8px; }}
.r-line {{ margin: 4px 0; line-height: 1.4; }}
@media print {{ @page {{ margin: 15mm; }} body {{ margin: 0; }} }}
</style>
</head>
<body>
{header_html}
<div class="r-title">{_esc(title)}</div>
{body}
<div style="margin-top:24px; text-align:center; font-size:10px; color:#666;">
  Generated by Lodge Soft
</div>
</body>
</html>"""
    return html