"""Room booking, overlap checks, and conversion to check-in."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from modules.lodge.models import (
    BOOKING_STATUS_BOOKED,
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_CHECKED_IN,
    STAY_STATUS_OPEN,
    Guest,
    Room,
    RoomBooking,
    RoomBookingAdvance,
    RoomBookingRoom,
    Stay,
    StayAdvance,
    StayRoom,
)
from modules.lodge.schemas.lodge import RoomAvailabilityRequest, RoomBookingIn, RoomConflictHit
from modules.lodge.services.cashbook_posting import CashbookPostingService
from modules.lodge.services.lodge import _money, get_or_create_guest, next_doc_number


def combine_dt(d: date, t: time | None, default: time | None = None) -> datetime:
    return datetime.combine(d, t or default or time(0, 0))


def ranges_overlap(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> bool:
    return start_a < end_b and start_b < end_a


def _fmt(dt: datetime) -> str:
    return dt.strftime("%d-%b-%Y %H:%M")


async def _room_number(session: AsyncSession, room_id: str) -> str:
    room = await session.get(Room, room_id)
    return room.room_number if room else room_id


async def find_room_conflicts(
    session: AsyncSession,
    room_id: str,
    start: datetime,
    end: datetime,
    *,
    exclude_booking_id: str | None = None,
    exclude_stay_id: str | None = None,
) -> list[RoomConflictHit]:
    if end <= start:
        raise ValueError("Departure date/time must be after arrival")

    hits: list[RoomConflictHit] = []
    room_no = await _room_number(session, room_id)

    booking_rows = (
        (
            await session.execute(
                select(RoomBookingRoom)
                .join(RoomBooking)
                .where(
                    RoomBookingRoom.room_id == room_id,
                    RoomBooking.status == BOOKING_STATUS_BOOKED,
                )
                .options(selectinload(RoomBookingRoom.booking).selectinload(RoomBooking.guest))
            )
        )
        .scalars()
        .all()
    )
    for br in booking_rows:
        bk = br.booking
        if exclude_booking_id and bk.id == exclude_booking_id:
            continue
        b_start = combine_dt(bk.arrival_date, bk.arrival_time)
        b_end = combine_dt(bk.departure_date, bk.departure_time, time(23, 59))
        if ranges_overlap(start, end, b_start, b_end):
            guest_name = bk.guest.name if bk.guest else None
            hits.append(
                RoomConflictHit(
                    room_id=room_id,
                    room_number=room_no,
                    kind="booking",
                    ref=bk.booking_number,
                    guest_name=guest_name,
                    start=b_start,
                    end=b_end,
                    message=(
                        f"Room {room_no} is booked from {_fmt(b_start)} to {_fmt(b_end)} "
                        f"({bk.booking_number}"
                        + (f" — {guest_name}" if guest_name else "")
                        + "). Maximum stay is until before that booking."
                    ),
                )
            )

    stay_rows = (
        (
            await session.execute(
                select(StayRoom)
                .join(Stay)
                .where(
                    StayRoom.room_id == room_id,
                    StayRoom.is_active.is_(True),
                    Stay.status == STAY_STATUS_OPEN,
                )
                .options(selectinload(StayRoom.stay).selectinload(Stay.guest))
            )
        )
        .scalars()
        .all()
    )
    for sr in stay_rows:
        stay = sr.stay
        if exclude_stay_id and stay.id == exclude_stay_id:
            continue
        s_start = combine_dt(stay.arrival_date, stay.arrival_time)
        if stay.expected_checkout_date:
            s_end = combine_dt(
                stay.expected_checkout_date,
                stay.expected_checkout_time,
                time(23, 59),
            )
        else:
            s_end = s_start + timedelta(days=365)
        if ranges_overlap(start, end, s_start, s_end):
            guest_name = stay.guest.name if stay.guest else None
            until = (
                _fmt(s_end)
                if stay.expected_checkout_date
                else "unknown (no expected checkout)"
            )
            hits.append(
                RoomConflictHit(
                    room_id=room_id,
                    room_number=room_no,
                    kind="stay",
                    ref=stay.stay_number,
                    guest_name=guest_name,
                    start=s_start,
                    end=s_end,
                    message=(
                        f"Room {room_no} is occupied from {_fmt(s_start)} until {until} "
                        f"({stay.stay_number}"
                        + (f" — {guest_name}" if guest_name else "")
                        + ")."
                    ),
                )
            )
    hits.sort(key=lambda h: h.start)
    return hits


async def check_rooms_available(
    session: AsyncSession,
    room_ids: list[str],
    start: datetime,
    end: datetime,
    *,
    exclude_booking_id: str | None = None,
    exclude_stay_id: str | None = None,
) -> tuple[list[RoomConflictHit], datetime | None]:
    all_hits: list[RoomConflictHit] = []
    max_checkout: datetime | None = None
    for rid in room_ids:
        hits = await find_room_conflicts(
            session,
            rid,
            start,
            end,
            exclude_booking_id=exclude_booking_id,
            exclude_stay_id=exclude_stay_id,
        )
        all_hits.extend(hits)
        for h in hits:
            if max_checkout is None or h.start < max_checkout:
                max_checkout = h.start
    return all_hits, max_checkout


async def availability_from_request(
    session: AsyncSession, body: RoomAvailabilityRequest
) -> tuple[list[RoomConflictHit], datetime | None]:
    start = combine_dt(body.from_date, body.from_time)
    end = combine_dt(body.to_date, body.to_time, time(23, 59))
    return await check_rooms_available(
        session,
        body.room_ids,
        start,
        end,
        exclude_booking_id=body.exclude_booking_id,
        exclude_stay_id=body.exclude_stay_id,
    )


def _booking_tariff(room: Room, is_ac: bool, override: float | None) -> float:
    if override is not None:
        return float(override)
    rt = room.room_type
    if not rt:
        return 0.0
    ac_rate = float(getattr(rt, "ac_tariff", 0) or 0)
    non_ac = float(rt.base_tariff or 0)
    return ac_rate if is_ac and ac_rate > 0 else non_ac


async def create_room_booking(
    session: AsyncSession,
    data: RoomBookingIn,
    *,
    collected_by: str | None = None,
) -> tuple[RoomBooking, RoomBookingAdvance | None]:
    start = combine_dt(data.arrival_date, data.arrival_time)
    end = combine_dt(data.departure_date, data.departure_time, time(23, 59))
    if end <= start:
        raise ValueError("Departure date/time must be after arrival date/time")

    room_ids = [r.room_id for r in data.rooms]
    rooms = (
        (
            await session.execute(
                select(Room).where(Room.id.in_(room_ids)).options(selectinload(Room.room_type))
            )
        )
        .scalars()
        .all()
    )
    room_map = {r.id: r for r in rooms}
    if len(room_map) != len(set(room_ids)):
        raise ValueError("One or more rooms not found")
    for r in rooms:
        if not r.is_active:
            raise ValueError(f"Room {r.room_number} is inactive")

    hits, max_co = await check_rooms_available(session, room_ids, start, end)
    if hits:
        extra = ""
        if max_co:
            extra = f" Try a period ending before {_fmt(max_co)}."
        raise ValueError(hits[0].message + extra)

    guest = await get_or_create_guest(
        session,
        data.mobile,
        name=data.name,
        address=data.address,
        id_card_number=data.id_card_number,
        email=data.email,
    )
    booking_no = await next_doc_number(session, "BK", RoomBooking, "booking_number")
    booking = RoomBooking(
        booking_number=booking_no,
        guest_id=guest.id,
        booked_by=data.booked_by,
        email=data.email or guest.email,
        arrival_date=data.arrival_date,
        arrival_time=data.arrival_time,
        departure_date=data.departure_date,
        departure_time=data.departure_time,
        number_of_guests=data.number_of_guests,
        number_of_adults=data.number_of_adults,
        number_of_children=data.number_of_children,
        status=BOOKING_STATUS_BOOKED,
        notes=data.notes,
    )
    session.add(booking)
    await session.flush()

    for item in data.rooms:
        room = room_map[item.room_id]
        session.add(
            RoomBookingRoom(
                booking_id=booking.id,
                room_id=room.id,
                tariff=_money(_booking_tariff(room, bool(item.is_ac), item.tariff)),
                is_ac=bool(item.is_ac),
            )
        )

    advance: RoomBookingAdvance | None = None
    if data.advance_amount and data.advance_amount > 0:
        advance = await collect_booking_advance(
            session,
            booking.id,
            float(data.advance_amount),
            payment_mode_id=data.payment_mode_id,
            collected_by=collected_by,
            remarks="Booking advance",
        )
    await session.flush()
    return booking, advance


async def collect_booking_advance(
    session: AsyncSession,
    booking_id: str,
    amount: float,
    *,
    payment_mode_id: str | None = None,
    collected_by: str | None = None,
    remarks: str | None = None,
) -> RoomBookingAdvance:
    booking = await session.get(RoomBooking, booking_id, options=[selectinload(RoomBooking.guest)])
    if not booking:
        raise ValueError("Booking not found")
    if booking.status != BOOKING_STATUS_BOOKED:
        raise ValueError("Cannot collect advance on a closed booking")

    receipt = await next_doc_number(session, "BKADV", RoomBookingAdvance, "receipt_number")
    adv = RoomBookingAdvance(
        booking_id=booking_id,
        amount=_money(amount),
        payment_mode_id=payment_mode_id,
        receipt_number=receipt,
        collected_at=datetime.now(timezone.utc),
        remarks=remarks,
        collected_by=collected_by,
    )
    session.add(adv)
    booking.advance_total = _money(float(booking.advance_total or 0) + amount)
    await session.flush()

    if payment_mode_id and amount > 0:
        guest = booking.guest or await session.get(Guest, booking.guest_id)
        guest_label = None
        if guest:
            guest_label = f"{guest.name or guest.mobile} · {booking.booking_number}"
        collected_day = (
            adv.collected_at.astimezone(timezone.utc).date() if adv.collected_at else date.today()
        )
        await CashbookPostingService(session).post_lodge_advance(
            advance_id=adv.id,
            receipt_number=receipt,
            voucher_date=collected_day,
            payment_mode_id=payment_mode_id,
            amount=Decimal(str(amount)),
            guest_label=guest_label,
            narration=remarks or f"Room booking advance — {booking.booking_number}",
        )
    return adv


async def cancel_room_booking(session: AsyncSession, booking_id: str) -> RoomBooking:
    booking = await session.get(RoomBooking, booking_id)
    if not booking:
        raise ValueError("Booking not found")
    if booking.status != BOOKING_STATUS_BOOKED:
        raise ValueError("Only open bookings can be cancelled")
    booking.status = BOOKING_STATUS_CANCELLED
    await session.flush()
    return booking


async def transfer_booking_advances_to_stay(
    session: AsyncSession, booking: RoomBooking, stay: Stay
) -> None:
    """Move booking advance amounts onto the stay without posting cashbook again."""
    advances = booking.advances or []
    for ba in advances:
        session.add(
            StayAdvance(
                stay_id=stay.id,
                amount=ba.amount,
                payment_mode_id=ba.payment_mode_id,
                receipt_number=ba.receipt_number,
                collected_at=ba.collected_at,
                remarks=ba.remarks or f"Adjusted from booking {booking.booking_number}",
                collected_by=ba.collected_by,
            )
        )
        stay.advance_total = _money(float(stay.advance_total or 0) + float(ba.amount or 0))
    booking.status = BOOKING_STATUS_CHECKED_IN
    booking.stay_id = stay.id
    await session.flush()


async def next_bookings_by_room(
    session: AsyncSession, from_dt: datetime | None = None
) -> dict[str, RoomBooking]:
    """Earliest upcoming booked reservation per room."""
    start = from_dt or datetime.now()
    rows = (
        (
            await session.execute(
                select(RoomBookingRoom)
                .join(RoomBooking)
                .where(RoomBooking.status == BOOKING_STATUS_BOOKED)
                .options(selectinload(RoomBookingRoom.booking).selectinload(RoomBooking.guest))
            )
        )
        .scalars()
        .all()
    )
    soonest: dict[str, RoomBooking] = {}
    for br in rows:
        bk = br.booking
        b_start = combine_dt(bk.arrival_date, bk.arrival_time)
        b_end = combine_dt(bk.departure_date, bk.departure_time, time(23, 59))
        if b_end <= start:
            continue
        prev = soonest.get(br.room_id)
        if prev is None or b_start < combine_dt(prev.arrival_date, prev.arrival_time):
            soonest[br.room_id] = bk
    return soonest