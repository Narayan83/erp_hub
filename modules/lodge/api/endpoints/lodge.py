"""Lodge API endpoints: rooms, guests, check-in, billing, party hall."""
from __future__ import annotations

import base64
import uuid
from datetime import date, time
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from erp_core.api.deps import get_current_user, get_session
from app.config import get_settings
from erp_core.models.auth import User
from modules.lodge.models import (
    ExtraBed,
    FoodBill,
    Guest,
    GstSlab,
    LodgeSettings,
    PartyHall,
    PartyHallBooking,
    Product,
    Room,
    RoomBooking,
    RoomBookingAdvance,
    RoomBookingRoom,
    RoomType,
    Stay,
    StayAdvance,
    StayRoom,
)
from modules.lodge.schemas.lodge import (
    AdditionalAdvanceRequest,
    BookingAdvanceIn,
    CheckInRequest,
    CheckInResponse,
    DirectBillRoom,
    DirectFinalBillRequest,
    ExtraBedIn,
    ExtraBedOut,
    FinalBillPreview,
    FinalBillRequest,
    FoodBillIn,
    FoodBillOut,
    GuestEnsure,
    GuestOut,
    GuestUpdate,
    GstSlabIn,
    GstSlabOut,
    LodgeSettingsIn,
    LodgeSettingsOut,
    PartyHallBookingIn,
    PartyHallBookingOut,
    PartyHallIn,
    PartyHallOut,
    ProductIn,
    ProductOut,
    RoomAvailabilityOut,
    RoomAvailabilityRequest,
    RoomBookingAdvanceOut,
    RoomBookingIn,
    RoomBookingOut,
    RoomBookingResponse,
    RoomBookingRoomOut,
    RoomChangeRequest,
    RoomCloseRequest,
    RoomIn,
    RoomOut,
    RoomShiftRequest,
    RoomStatusUpdate,
    RoomTypeIn,
    RoomTypeOut,
    StayAdvanceOut,
    StayOut,
    StayRoomOut,
    StayRoomUpdate,
    ScannerAcquireIn,
)
import modules.lodge.services as svc
import modules.lodge.services.lodge_billing as billing
import modules.lodge.services.room_booking as booking_svc

router = APIRouter()


def _guest_media_dir() -> Path:
    settings = get_settings()
    d = Path(settings.guest_images_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _guest_out(g: Guest) -> GuestOut:
    photo_url = f"/media/guests/{Path(g.photo_path).name}" if g.photo_path else None
    id_url = f"/media/guests/{Path(g.id_proof_path).name}" if g.id_proof_path else None
    return GuestOut(
        id=g.id,
        mobile=g.mobile,
        name=g.name,
        address=g.address,
        id_card_number=g.id_card_number,
        email=g.email,
        photo_path=g.photo_path,
        id_proof_path=g.id_proof_path,
        photo_url=photo_url,
        id_proof_url=id_url,
    )


def _stay_room_out(sr: StayRoom) -> StayRoomOut:
    return StayRoomOut(
        id=sr.id,
        room_id=sr.room_id,
        room_number=sr.room.room_number if sr.room else None,
        room_type_name=sr.room.room_type.name if sr.room and sr.room.room_type else None,
        from_date=sr.from_date,
        to_date=sr.to_date,
        tariff=float(sr.tariff),
        is_ac=bool(getattr(sr, "is_ac", False)),
        is_active=sr.is_active,
        allocation_type=sr.allocation_type,
        notes=sr.notes,
    )


def _room_out(r: Room, sr: StayRoom | None = None) -> RoomOut:
    guest = sr.stay.guest if sr and sr.stay else None
    rt = r.room_type
    return RoomOut(
        id=r.id,
        room_number=r.room_number,
        floor=r.floor,
        room_type_id=r.room_type_id,
        room_type_name=rt.name if rt else None,
        base_tariff=float(rt.base_tariff) if rt else 0,
        ac_tariff=float(getattr(rt, "ac_tariff", 0) or 0) if rt else 0,
        status=r.status,
        notes=r.notes,
        sort_order=r.sort_order,
        is_active=r.is_active,
        guest_name=guest.name if guest else None,
        guest_mobile=guest.mobile if guest else None,
        stay_id=sr.stay_id if sr else None,
        stay_number=sr.stay.stay_number if sr and sr.stay else None,
        next_booking_id=None,
        next_booking_number=None,
        next_booking_start=None,
        next_booking_guest=None,
    )


async def _load_stay(session: AsyncSession, stay_id: str) -> Stay:
    stay = (
        await session.execute(
            select(Stay)
            .where(Stay.id == stay_id)
            .options(
                selectinload(Stay.guest),
                selectinload(Stay.rooms).selectinload(StayRoom.room).selectinload(Room.room_type),
                selectinload(Stay.advances),
            )
        )
    ).scalar_one_or_none()
    if not stay:
        raise HTTPException(404, "Stay not found")
    return stay


def _stay_out(stay: Stay) -> StayOut:
    return StayOut(
        id=stay.id,
        stay_number=stay.stay_number,
        guest_id=stay.guest_id,
        guest=_guest_out(stay.guest) if stay.guest else None,
        booked_by=stay.booked_by,
        email=stay.email,
        arrival_date=stay.arrival_date,
        arrival_time=stay.arrival_time,
        number_of_guests=stay.number_of_guests,
        number_of_adults=stay.number_of_adults,
        number_of_children=getattr(stay, "number_of_children", 0) or 0,
        status=stay.status,
        final_bill_done=stay.final_bill_done,
        checkout_date=stay.checkout_date,
        expected_checkout_date=getattr(stay, "expected_checkout_date", None),
        expected_checkout_time=getattr(stay, "expected_checkout_time", None),
        notes=stay.notes,
        room_charges=float(stay.room_charges or 0),
        extra_bed_charges=float(stay.extra_bed_charges or 0),
        food_charges=float(stay.food_charges or 0),
        party_hall_charges=float(stay.party_hall_charges or 0),
        gst_amount=float(stay.gst_amount or 0),
        total_amount=float(stay.total_amount or 0),
        advance_total=float(stay.advance_total or 0),
        balance_amount=float(stay.balance_amount or 0),
        bill_number=stay.bill_number,
        rooms=[_stay_room_out(r) for r in stay.rooms],
        advances=[
            StayAdvanceOut(
                id=a.id,
                amount=float(a.amount),
                receipt_number=a.receipt_number,
                collected_at=a.collected_at,
                remarks=a.remarks,
                payment_mode_id=a.payment_mode_id,
            )
            for a in stay.advances
        ],
    )


# ---------- Room types ----------
@router.get("/room-types", response_model=list[RoomTypeOut])
async def list_room_types(session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)):
    rows = (await session.execute(select(RoomType).order_by(RoomType.sort_order, RoomType.name))).scalars().all()
    return rows


@router.post("/room-types", response_model=RoomTypeOut)
async def create_room_type(
    body: RoomTypeIn, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = RoomType(**body.model_dump())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.put("/room-types/{item_id}", response_model=RoomTypeOut)
async def update_room_type(
    item_id: str,
    body: RoomTypeIn,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    row = await session.get(RoomType, item_id)
    if not row:
        raise HTTPException(404, "Not found")
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


@router.delete("/room-types/{item_id}")
async def delete_room_type(
    item_id: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = await session.get(RoomType, item_id)
    if not row:
        raise HTTPException(404, "Not found")
    await session.delete(row)
    await session.commit()
    return {"ok": True}


# ---------- Rooms ----------
@router.get("/rooms", response_model=list[RoomOut])
async def list_rooms(
    status: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    q = select(Room).options(selectinload(Room.room_type)).where(Room.is_active.is_(True))
    if status:
        q = q.where(Room.status == status)
    q = q.order_by(Room.sort_order, Room.room_number)
    rooms = (await session.execute(q)).scalars().all()

    # Attach current guest info for occupied rooms
    active_srs = (
        (
            await session.execute(
                select(StayRoom)
                .where(StayRoom.is_active.is_(True))
                .options(selectinload(StayRoom.stay).selectinload(Stay.guest))
            )
        )
        .scalars()
        .all()
    )
    by_room = {sr.room_id: sr for sr in active_srs}

    soonest = await booking_svc.next_bookings_by_room(session)

    out: list[RoomOut] = []
    for r in rooms:
        sr = by_room.get(r.id)
        row = _room_out(r, sr)
        bk = soonest.get(r.id)
        if bk:
            start = booking_svc.combine_dt(bk.arrival_date, bk.arrival_time)
            row.next_booking_id = bk.id
            row.next_booking_number = bk.booking_number
            row.next_booking_start = start.strftime("%Y-%m-%d %H:%M")
            row.next_booking_guest = bk.guest.name if bk.guest else None
        out.append(row)
    return out


@router.post("/rooms", response_model=RoomOut)
async def create_room(
    body: RoomIn, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = Room(**body.model_dump())
    session.add(row)
    await session.commit()
    loaded = (
        await session.execute(
            select(Room).where(Room.id == row.id).options(selectinload(Room.room_type))
        )
    ).scalar_one()
    return _room_out(loaded)


@router.put("/rooms/{item_id}", response_model=RoomOut)
async def update_room(
    item_id: str,
    body: RoomIn,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    row = await session.get(Room, item_id)
    if not row:
        raise HTTPException(404, "Not found")
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    await session.commit()
    loaded = (
        await session.execute(
            select(Room).where(Room.id == row.id).options(selectinload(Room.room_type))
        )
    ).scalar_one()
    return _room_out(loaded)


@router.patch("/rooms/{item_id}/status", response_model=RoomOut)
async def patch_room_status(
    item_id: str,
    body: RoomStatusUpdate,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    row = await session.get(Room, item_id, options=[selectinload(Room.room_type)])
    if not row:
        raise HTTPException(404, "Not found")
    allowed = {"vacant", "occupied", "cleaning", "maintenance"}
    if body.status not in allowed:
        raise HTTPException(400, f"Status must be one of {allowed}")
    # Prevent marking vacant while occupied stay active
    if body.status == "vacant":
        active = (
            await session.execute(
                select(StayRoom).where(StayRoom.room_id == item_id, StayRoom.is_active.is_(True))
            )
        ).scalar_one_or_none()
        if active:
            raise HTTPException(400, "Room has an active stay — close or change room first")
    row.status = body.status
    await session.commit()
    return _room_out(row)


@router.delete("/rooms/{item_id}")
async def delete_room(
    item_id: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = await session.get(Room, item_id)
    if not row:
        raise HTTPException(404, "Not found")
    active = (
        await session.execute(
            select(StayRoom).where(StayRoom.room_id == item_id, StayRoom.is_active.is_(True))
        )
    ).scalar_one_or_none()
    if active or row.status == "occupied":
        raise HTTPException(400, "Cannot delete an occupied room — close or change room first")
    row.is_active = False
    await session.commit()
    return {"ok": True}


# ---------- Guests ----------
@router.get("/guests/by-mobile/{mobile}", response_model=GuestOut | None)
async def guest_by_mobile(
    mobile: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    g = (await session.execute(select(Guest).where(Guest.mobile == mobile.strip()))).scalar_one_or_none()
    return _guest_out(g) if g else None


@router.post("/guests/ensure", response_model=GuestOut)
async def ensure_guest(
    body: GuestEnsure,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    """Get or create guest by mobile so photo/ID can be scanned before check-in."""
    g = await svc.get_or_create_guest(
        session,
        body.mobile,
        name=body.name,
        address=body.address,
        id_card_number=body.id_card_number,
        email=body.email,
    )
    await session.commit()
    await session.refresh(g)
    return _guest_out(g)


@router.put("/guests/{guest_id}", response_model=GuestOut)
async def update_guest(
    guest_id: str,
    body: GuestUpdate,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    g = await session.get(Guest, guest_id)
    if not g:
        raise HTTPException(404, "Guest not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(g, k, v)
    await session.commit()
    await session.refresh(g)
    return _guest_out(g)


@router.post("/guests/{guest_id}/photo", response_model=GuestOut)
async def upload_guest_photo(
    guest_id: str,
    file: UploadFile | None = File(None),
    data_url: str | None = Form(None),
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    g = await session.get(Guest, guest_id)
    if not g:
        raise HTTPException(404, "Guest not found")
    old = g.photo_path
    path = await _save_guest_image(file, data_url, prefix="photo")
    g.photo_path = str(path)
    await session.commit()
    await session.refresh(g)
    _delete_guest_image(old, keep=str(path))
    return _guest_out(g)


@router.post("/guests/{guest_id}/id-proof", response_model=GuestOut)
async def upload_guest_id_proof(
    guest_id: str,
    file: UploadFile | None = File(None),
    data_url: str | None = Form(None),
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    g = await session.get(Guest, guest_id)
    if not g:
        raise HTTPException(404, "Guest not found")
    old = g.id_proof_path
    path = await _save_guest_image(file, data_url, prefix="id")
    g.id_proof_path = str(path)
    await session.commit()
    await session.refresh(g)
    _delete_guest_image(old, keep=str(path))
    return _guest_out(g)


def _delete_guest_image(old_path: str | None, *, keep: str | None = None) -> None:
    if not old_path:
        return
    if keep and Path(old_path).resolve() == Path(keep).resolve():
        return
    try:
        p = Path(old_path)
        if p.is_file():
            p.unlink(missing_ok=True)
    except OSError:
        pass


async def _save_guest_image(
    file: UploadFile | None, data_url: str | None, *, prefix: str
) -> Path:
    folder = _guest_media_dir()
    name = f"{prefix}_{uuid.uuid4().hex}.jpg"
    dest = folder / name
    if file is not None:
        content = await file.read()
        if not content:
            raise HTTPException(400, "Empty image file")
        dest.write_bytes(content)
        return dest
    if data_url:
        raw = data_url
        if "," in raw:
            raw = raw.split(",", 1)[1]
        content = base64.b64decode(raw)
        if not content:
            raise HTTPException(400, "Empty image data")
        dest.write_bytes(content)
        return dest
    raise HTTPException(400, "Provide file or data_url")


# ---------- Scanners ----------
@router.get("/scanners")
async def list_scanners(
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    """List Windows WIA scanners / MFPs on this PC (e.g. Canon MF3010)."""
    import asyncio
    import sys

    from modules.lodge.services import wia_scanner

    settings = await svc.get_or_create_settings(session)
    scan_path = getattr(settings, "scan_pictures_path", None)
    devices = await asyncio.to_thread(wia_scanner.list_scanners)
    return {
        "available": wia_scanner.wia_available(),
        "platform": sys.platform,
        "devices": devices,
        "scan_pictures_path": scan_path or str(wia_scanner.pictures_folder()),
        "hint": (
            "Select Canon MF3010 (or your scanner), then click Scan ID. "
            "Windows scan dialog may open — place the ID on the glass and scan."
            if wia_scanner.wia_available()
            else "Install pywin32 on this PC: pip install pywin32"
        ),
    }


@router.post("/scanners/acquire")
async def acquire_scanner(
    body: ScannerAcquireIn | None = None,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    """Acquire one page from a Windows WIA scanner (opens scan UI if needed)."""
    import asyncio

    from modules.lodge.services import wia_scanner

    settings = await svc.get_or_create_settings(session)
    scan_path = getattr(settings, "scan_pictures_path", None)
    device_id = body.device_id if body else None
    try:
        data_url = await asyncio.to_thread(
            wia_scanner.acquire_scan_data_url,
            device_id,
            pictures_path=scan_path,
        )
    except RuntimeError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"Scanner error: {exc}") from exc
    return {"data_url": data_url}


@router.post("/scanners/import-latest")
async def import_latest_scanner_file(
    minutes: float = Query(30, ge=1, le=240),
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    """Import newest JPEG from lodge scan Pictures folder."""
    import asyncio
    import base64

    from modules.lodge.services import wia_scanner

    settings = await svc.get_or_create_settings(session)
    scan_path = getattr(settings, "scan_pictures_path", None)

    def _run():
        return wia_scanner.import_latest_scan(minutes=minutes, pictures_path=scan_path)

    try:
        raw, path = await asyncio.to_thread(_run)
    except RuntimeError as exc:
        raise HTTPException(400, str(exc)) from exc
    b64 = base64.b64encode(raw).decode("ascii")
    return {
        "data_url": f"data:image/jpeg;base64,{b64}",
        "path": path,
    }


@router.post("/scanners/open-pictures")
async def open_pictures_folder(
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    from modules.lodge.services import wia_scanner

    settings = await svc.get_or_create_settings(session)
    scan_path = getattr(settings, "scan_pictures_path", None)
    folder = wia_scanner.open_pictures_folder(scan_path)
    return {"folder": folder}


# ---------- Check-in / stays ----------
@router.post("/check-in", response_model=CheckInResponse)
async def check_in(
    body: CheckInRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    try:
        stay, advance = await svc.perform_check_in(
            session, body, collected_by=user.full_name or user.email
        )
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc

    stay = await _load_stay(session, stay.id)
    receipt_html = None
    adv_out = None
    if advance:
        tariffs = [float(r.tariff) for r in stay.rooms if r.is_active]
        settings = await svc.get_or_create_settings(session)
        gst_est = await svc.estimate_gst_in_amount(session, float(advance.amount), tariffs)
        receipt_html = await svc.build_receipt_html(
            session,
            title="Advance Receipt",
            receipt_number=advance.receipt_number,
            guest_name=stay.guest.name if stay.guest else None,
            mobile=stay.guest.mobile if stay.guest else body.mobile,
            amount=float(advance.amount),
            stay_number=stay.stay_number,
            remarks=advance.remarks,
            collected_at=advance.collected_at,
            gst_amount=gst_est,
            guest_address=stay.guest.address if stay.guest else body.address,
            gst_inclusive=bool(getattr(settings, "gst_inclusive", True)),
        )
        adv_out = StayAdvanceOut(
            id=advance.id,
            amount=float(advance.amount),
            receipt_number=advance.receipt_number,
            collected_at=advance.collected_at,
            remarks=advance.remarks,
            payment_mode_id=advance.payment_mode_id,
        )
    return CheckInResponse(stay=_stay_out(stay), advance=adv_out, receipt_html=receipt_html)


@router.get("/stays", response_model=list[StayOut])
async def list_stays(
    status: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    q = (
        select(Stay)
        .options(
            selectinload(Stay.guest),
            selectinload(Stay.rooms).selectinload(StayRoom.room).selectinload(Room.room_type),
            selectinload(Stay.advances),
        )
        .order_by(Stay.created_at.desc())
        .limit(200)
    )
    if status:
        q = q.where(Stay.status == status)
    rows = (await session.execute(q)).scalars().all()
    return [_stay_out(s) for s in rows]


@router.get("/stays/{stay_id}", response_model=StayOut)
async def get_stay(
    stay_id: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    return _stay_out(await _load_stay(session, stay_id))


@router.post("/advances", response_model=CheckInResponse)
async def additional_advance(
    body: AdditionalAdvanceRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    try:
        adv = await svc.collect_advance(
            session,
            body.stay_id,
            body.amount,
            payment_mode_id=body.payment_mode_id,
            collected_by=user.full_name or user.email,
            remarks=body.remarks,
        )
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc

    stay = await _load_stay(session, body.stay_id)
    tariffs = [float(r.tariff) for r in stay.rooms if r.is_active]
    settings = await svc.get_or_create_settings(session)
    gst_est = await svc.estimate_gst_in_amount(session, float(adv.amount), tariffs)
    receipt_html = await svc.build_receipt_html(
        session,
        title="Advance Receipt",
        receipt_number=adv.receipt_number,
        guest_name=stay.guest.name if stay.guest else None,
        mobile=stay.guest.mobile if stay.guest else None,
        amount=float(adv.amount),
        stay_number=stay.stay_number,
        remarks=adv.remarks,
        collected_at=adv.collected_at,
        gst_amount=gst_est,
        guest_address=stay.guest.address if stay.guest else None,
        gst_inclusive=bool(getattr(settings, "gst_inclusive", True)),
    )
    return CheckInResponse(
        stay=_stay_out(stay),
        advance=StayAdvanceOut(
            id=adv.id,
            amount=float(adv.amount),
            receipt_number=adv.receipt_number,
            collected_at=adv.collected_at,
            remarks=adv.remarks,
            payment_mode_id=adv.payment_mode_id,
        ),
        receipt_html=receipt_html,
    )


@router.post("/room-change", response_model=StayOut)
async def room_change(
    body: RoomChangeRequest,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    try:
        sr = await svc.change_room(session, body.stay_room_id, body.new_room_id, body.notes)
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    return _stay_out(await _load_stay(session, sr.stay_id))


@router.post("/room-shift", response_model=StayOut)
async def room_shift(
    body: RoomShiftRequest,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    try:
        sr = await svc.shift_room(
            session,
            body.stay_room_id,
            body.new_room_id,
            body.shift_date,
            body.new_tariff,
            body.notes,
        )
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    return _stay_out(await _load_stay(session, sr.stay_id))


@router.post("/room-close", response_model=StayOut)
async def room_close(
    body: RoomCloseRequest,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    try:
        ids = list(body.stay_room_ids or [])
        if body.stay_room_id:
            ids.append(body.stay_room_id)
        sr = await svc.close_rooms(session, ids, body.close_date, body.notes)
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    return _stay_out(await _load_stay(session, sr.stay_id))


@router.post("/extra-beds", response_model=ExtraBedOut)
async def create_extra_bed(
    body: ExtraBedIn, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    amount = round(body.quantity * body.rate, 2)
    row = ExtraBed(**body.model_dump(), amount=amount)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.get("/extra-beds", response_model=list[ExtraBedOut])
async def list_extra_beds(
    stay_id: str | None = None,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    q = select(ExtraBed).order_by(ExtraBed.entry_date.desc()).limit(200)
    if stay_id:
        q = q.where(ExtraBed.stay_id == stay_id)
    return (await session.execute(q)).scalars().all()


@router.delete("/extra-beds/{item_id}")
async def delete_extra_bed(
    item_id: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = await session.get(ExtraBed, item_id)
    if not row:
        raise HTTPException(404, "Not found")
    await session.delete(row)
    await session.commit()
    return {"ok": True}


@router.post("/food-bills", response_model=FoodBillOut)
async def create_food_bill(
    body: FoodBillIn, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    total = body.amount + (0 if body.gst_included else body.gst_amount)
    if body.gst_included or not body.apply_gst:
        total = body.amount
    row = FoodBill(**body.model_dump(), total_amount=round(total, 2))
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.get("/food-bills", response_model=list[FoodBillOut])
async def list_food_bills(
    stay_id: str | None = None,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    q = select(FoodBill).order_by(FoodBill.bill_date.desc()).limit(200)
    if stay_id:
        q = q.where(FoodBill.stay_id == stay_id)
    return (await session.execute(q)).scalars().all()


@router.delete("/food-bills/{item_id}")
async def delete_food_bill(
    item_id: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = await session.get(FoodBill, item_id)
    if not row:
        raise HTTPException(404, "Not found")
    await session.delete(row)
    await session.commit()
    return {"ok": True}


@router.get("/final-bill/{stay_id}", response_model=FinalBillPreview)
async def preview_final_bill(
    stay_id: str,
    checkout_date: date | None = None,
    checkout_time: time | None = None,
    gst_mode: str | None = None,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    try:
        preview = await svc.compute_final_bill(
            session,
            stay_id,
            checkout_date,
            gst_mode=gst_mode,
            checkout_time=checkout_time,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return FinalBillPreview(
        stay_id=preview["stay_id"],
        stay_number=preview["stay_number"],
        guest_name=preview.get("guest_name"),
        guest_mobile=preview.get("guest_mobile"),
        guest_address=preview.get("guest_address"),
        guest_id=preview.get("guest_id"),
        room_lines=preview["room_lines"],
        extra_bed_lines=preview.get("extra_bed_lines") or [],
        food_lines=preview.get("food_lines") or [],
        room_charges=preview["room_charges"],
        extra_bed_charges=preview["extra_bed_charges"],
        extra_bed_gst=preview.get("extra_bed_gst") or 0,
        food_charges=preview["food_charges"],
        food_gst=preview.get("food_gst") or 0,
        party_hall_charges=preview["party_hall_charges"],
        gst_amount=preview["gst_amount"],
        subtotal=preview["subtotal"],
        total_amount=preview["total_amount"],
        advance_total=preview["advance_total"],
        balance_amount=preview["balance_amount"],
        gst_breakdown=preview["gst_breakdown"],
        company=preview.get("company"),
        checkout_time=preview.get("checkout_time"),
        bill_number=preview.get("bill_number"),
        final_bill_done=bool(preview.get("final_bill_done")),
        is_direct=bool(preview.get("is_direct")),
        gst_mode=preview.get("gst_mode") or "cgst_sgst",
        cgst_amount=preview.get("cgst_amount") or 0,
        sgst_amount=preview.get("sgst_amount") or 0,
        igst_amount=preview.get("igst_amount") or 0,
        billing_cycle=preview.get("billing_cycle") or "24h",
        gst_inclusive=bool(preview.get("gst_inclusive", True)),
    )


@router.post("/final-bill", response_model=StayOut)
async def post_final_bill(
    body: FinalBillRequest,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    try:
        stay = await svc.finalize_bill(
            session,
            body.stay_id,
            body.checkout_date,
            guest_name=body.guest_name,
            guest_address=body.guest_address,
            checkout_time=body.checkout_time,
            gst_mode=body.gst_mode,
            room_lines=body.room_lines,
        )
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    return _stay_out(await _load_stay(session, stay.id))


# ---------- GST slabs & settings ----------
@router.get("/gst-slabs", response_model=list[GstSlabOut])
async def list_gst_slabs(
    apply_to: str | None = None,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    q = select(GstSlab).order_by(GstSlab.apply_to, GstSlab.min_amount)
    if apply_to:
        q = q.where(GstSlab.apply_to == apply_to)
    return (await session.execute(q)).scalars().all()


@router.post("/gst-slabs", response_model=GstSlabOut)
async def create_gst_slab(
    body: GstSlabIn, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = GstSlab(**body.model_dump())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.put("/gst-slabs/{item_id}", response_model=GstSlabOut)
async def update_gst_slab(
    item_id: str,
    body: GstSlabIn,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    row = await session.get(GstSlab, item_id)
    if not row:
        raise HTTPException(404, "Not found")
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


@router.delete("/gst-slabs/{item_id}")
async def delete_gst_slab(
    item_id: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = await session.get(GstSlab, item_id)
    if not row:
        raise HTTPException(404, "Not found")
    await session.delete(row)
    await session.commit()
    return {"ok": True}


@router.get("/settings", response_model=LodgeSettingsOut)
async def get_lodge_settings(
    session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    return await svc.get_or_create_settings(session)


@router.put("/settings", response_model=LodgeSettingsOut)
async def update_lodge_settings(
    body: LodgeSettingsIn,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    row = await svc.get_or_create_settings(session)
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


# ---------- Party hall ----------
@router.get("/party-halls", response_model=list[PartyHallOut])
async def list_party_halls(session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)):
    return (await session.execute(select(PartyHall).order_by(PartyHall.name))).scalars().all()


@router.post("/party-halls", response_model=PartyHallOut)
async def create_party_hall(
    body: PartyHallIn, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = PartyHall(**body.model_dump())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.put("/party-halls/{item_id}", response_model=PartyHallOut)
async def update_party_hall(
    item_id: str,
    body: PartyHallIn,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    row = await session.get(PartyHall, item_id)
    if not row:
        raise HTTPException(404, "Not found")
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


@router.get("/products", response_model=list[ProductOut])
async def list_products(session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)):
    return (
        await session.execute(select(Product).where(Product.is_active == True).order_by(Product.sort_order, Product.name))
    ).scalars().all()


@router.post("/products", response_model=ProductOut)
async def create_product(
    body: ProductIn, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = Product(**body.model_dump())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.put("/products/{item_id}", response_model=ProductOut)
async def update_product(
    item_id: str,
    body: ProductIn,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    row = await session.get(Product, item_id)
    if not row:
        raise HTTPException(404, "Product not found")
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


@router.delete("/products/{item_id}")
async def delete_product(
    item_id: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = await session.get(Product, item_id)
    if not row:
        raise HTTPException(404, "Product not found")
    await session.delete(row)
    await session.commit()
    return {"ok": True}


@router.post("/party-hall-bookings", response_model=PartyHallBookingOut)
async def create_party_booking(
    body: PartyHallBookingIn,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    hall = await session.get(PartyHall, body.party_hall_id)
    if not hall:
        raise HTTPException(404, "Party hall not found")
    tariff = body.tariff if body.tariff is not None else float(hall.base_tariff)
    gst_pct = await svc.resolve_gst_percent(session, tariff, "party_hall")
    settings = await svc.get_or_create_settings(session)
    inclusive = bool(getattr(settings, "gst_inclusive", True))
    _, gst_amt, total = svc.split_gst(tariff, gst_pct, inclusive=inclusive)
    booking_no = await svc.next_doc_number(session, "PH", PartyHallBooking, "booking_number")
    row = PartyHallBooking(
        booking_number=booking_no,
        party_hall_id=body.party_hall_id,
        stay_id=body.stay_id,
        guest_name=body.guest_name,
        mobile=body.mobile,
        event_date=body.event_date,
        from_time=body.from_time,
        to_time=body.to_time,
        tariff=tariff,
        gst_amount=gst_amt,
        total_amount=total,
        advance_amount=body.advance_amount,
        balance_amount=round(total - body.advance_amount, 2),
        remarks=body.remarks,
        status="booked",
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return PartyHallBookingOut(
        id=row.id,
        booking_number=row.booking_number,
        party_hall_id=row.party_hall_id,
        party_hall_name=hall.name,
        stay_id=row.stay_id,
        guest_name=row.guest_name,
        mobile=row.mobile,
        event_date=row.event_date,
        from_time=row.from_time,
        to_time=row.to_time,
        tariff=float(row.tariff),
        gst_amount=float(row.gst_amount),
        total_amount=float(row.total_amount),
        advance_amount=float(row.advance_amount),
        balance_amount=float(row.balance_amount),
        status=row.status,
        remarks=row.remarks,
    )


@router.get("/party-hall-bookings", response_model=list[PartyHallBookingOut])
async def list_party_bookings(
    session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    rows = (
        (
            await session.execute(
                select(PartyHallBooking)
                .options(selectinload(PartyHallBooking.party_hall))
                .order_by(PartyHallBooking.event_date.desc())
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    return [
        PartyHallBookingOut(
            id=r.id,
            booking_number=r.booking_number,
            party_hall_id=r.party_hall_id,
            party_hall_name=r.party_hall.name if r.party_hall else None,
            stay_id=r.stay_id,
            guest_name=r.guest_name,
            mobile=r.mobile,
            event_date=r.event_date,
            from_time=r.from_time,
            to_time=r.to_time,
            tariff=float(r.tariff),
            gst_amount=float(r.gst_amount),
            total_amount=float(r.total_amount),
            advance_amount=float(r.advance_amount),
            balance_amount=float(r.balance_amount),
            status=r.status,
            remarks=r.remarks,
        )
        for r in rows
    ]


@router.get("/analytics")
async def lodge_analytics(
    session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    return await svc.room_dashboard_stats(session)


# ---------- Stay room edit / direct bill / reports ----------
@router.patch("/stay-rooms/{item_id}", response_model=StayRoomOut)
async def patch_stay_room(
    item_id: str,
    body: StayRoomUpdate,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    try:
        sr = await svc.update_stay_room(
            session,
            item_id,
            tariff=body.tariff,
            from_date=body.from_date,
            to_date=body.to_date,
        )
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    loaded = (
        await session.execute(
            select(StayRoom)
            .where(StayRoom.id == sr.id)
            .options(selectinload(StayRoom.room).selectinload(Room.room_type))
        )
    ).scalar_one()
    return _stay_room_out(loaded)


@router.post("/stays/{stay_id}/rooms", response_model=StayRoomOut)
async def add_stay_room_endpoint(
    stay_id: str,
    body: DirectBillRoom,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    try:
        sr = await svc.add_room_to_stay(
            session,
            stay_id,
            body.room_id,
            tariff=body.tariff,
            from_date=body.from_date,
            to_date=body.to_date,
        )
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    loaded = (
        await session.execute(
            select(StayRoom)
            .where(StayRoom.id == sr.id)
            .options(selectinload(StayRoom.room).selectinload(Room.room_type))
        )
    ).scalar_one()
    return _stay_room_out(loaded)


@router.post("/direct-final-bill")
async def direct_final_bill(
    body: DirectFinalBillRequest,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    from datetime import date as date_cls

    arrival = body.arrival_date or body.checkout_date or date_cls.today()
    try:
        stay = await billing.create_direct_stay(
            session,
            mobile=body.mobile,
            name=body.name,
            address=body.address,
            arrival_date=arrival,
            rooms=[r.model_dump() for r in body.rooms],
            food_items=[f.model_dump() for f in body.food_items],
            extra_beds=[e.model_dump() for e in body.extra_beds],
        )
        preview = None
        if body.finalize:
            if body.checkout_time is None:
                raise ValueError("Checkout time is required to finalize")
            stay = await svc.finalize_bill(
                session,
                stay.id,
                body.checkout_date or arrival,
                guest_name=body.name,
                guest_address=body.address,
                checkout_time=body.checkout_time,
            )
        await session.commit()
        preview = await svc.compute_final_bill(session, stay.id, body.checkout_date or arrival)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    return {
        "stay_id": stay.id,
        "stay_number": stay.stay_number,
        "bill_number": stay.bill_number,
        "final_bill_done": stay.final_bill_done,
        "preview": {
            k: v
            for k, v in preview.items()
            if k not in ("stay", "settings")
        },
    }


@router.post("/final-bill/recompute", response_model=StayOut)
async def recompute_final_bill(
    body: FinalBillRequest,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    try:
        stay = await svc.recompute_closed_bill(
            session,
            body.stay_id,
            body.checkout_date,
            guest_name=body.guest_name,
            guest_address=body.guest_address,
            checkout_time=body.checkout_time,
            gst_mode=body.gst_mode,
            room_lines=body.room_lines,
        )
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    return _stay_out(await _load_stay(session, stay.id))


@router.get("/bills/search")
async def search_final_bills(
    q: str | None = None,
    bill_number: str | None = None,
    mobile: str | None = None,
    name: str | None = None,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    rows = await billing.search_bills(
        session, q=q, bill_number=bill_number, mobile=mobile, name=name
    )
    return [
        {
            "id": s.id,
            "stay_number": s.stay_number,
            "bill_number": s.bill_number,
            "checkout_date": str(s.checkout_date) if s.checkout_date else None,
            "checkout_time": s.checkout_time.strftime("%H:%M") if s.checkout_time else None,
            "total_amount": float(s.total_amount or 0),
            "balance_amount": float(s.balance_amount or 0),
            "guest_name": s.guest.name if s.guest else None,
            "guest_mobile": s.guest.mobile if s.guest else None,
        }
        for s in rows
    ]


@router.get("/reports/daily-collection")
async def report_daily_collection(
    day: date | None = None,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    from datetime import date as date_cls

    return await billing.daily_collection_report(session, day or date_cls.today())


@router.get("/reports/gst-details")
async def report_gst_details(
    date_from: date,
    date_to: date,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    return await billing.gst_details_report(session, date_from, date_to)


@router.get("/reports/room-collection")
async def report_room_collection(
    date_from: date,
    date_to: date,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    return await billing.room_collection_report(session, date_from, date_to)


@router.get("/reports/daywise-collection")
async def report_daywise_collection(
    date_from: date,
    date_to: date,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    return await billing.daywise_collection_report(session, date_from, date_to)


def _booking_room_out(br: RoomBookingRoom) -> RoomBookingRoomOut:
    return RoomBookingRoomOut(
        id=br.id,
        room_id=br.room_id,
        room_number=br.room.room_number if br.room else None,
        room_type_name=br.room.room_type.name if br.room and br.room.room_type else None,
        tariff=float(br.tariff),
        is_ac=bool(br.is_ac),
    )


def _booking_out(row: RoomBooking, stay_number: str | None = None) -> RoomBookingOut:
    return RoomBookingOut(
        id=row.id,
        booking_number=row.booking_number,
        guest_id=row.guest_id,
        guest=_guest_out(row.guest) if row.guest else None,
        booked_by=row.booked_by,
        email=row.email,
        arrival_date=row.arrival_date,
        arrival_time=row.arrival_time,
        departure_date=row.departure_date,
        departure_time=row.departure_time,
        number_of_guests=row.number_of_guests,
        number_of_adults=row.number_of_adults,
        number_of_children=row.number_of_children or 0,
        status=row.status,
        notes=row.notes,
        stay_id=row.stay_id,
        stay_number=stay_number,
        advance_total=float(row.advance_total or 0),
        rooms=[_booking_room_out(r) for r in (row.rooms or [])],
        advances=[
            RoomBookingAdvanceOut(
                id=a.id,
                amount=float(a.amount),
                receipt_number=a.receipt_number,
                collected_at=a.collected_at,
                remarks=a.remarks,
                payment_mode_id=a.payment_mode_id,
            )
            for a in (row.advances or [])
        ],
    )


_BOOKING_LOAD = (
    selectinload(RoomBooking.guest),
    selectinload(RoomBooking.rooms).selectinload(RoomBookingRoom.room).selectinload(Room.room_type),
    selectinload(RoomBooking.advances),
)


async def _load_booking(session: AsyncSession, booking_id: str) -> RoomBooking:
    row = (
        await session.execute(
            select(RoomBooking).where(RoomBooking.id == booking_id).options(*_BOOKING_LOAD)
        )
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(404, "Booking not found")
    return row


@router.post("/bookings", response_model=RoomBookingResponse)
async def create_room_booking(
    body: RoomBookingIn,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    try:
        booking, advance = await booking_svc.create_room_booking(
            session, body, collected_by=user.full_name or user.email
        )
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc

    booking = await _load_booking(session, booking.id)
    receipt_html = None
    adv_out = None
    if advance:
        settings = await svc.get_or_create_settings(session)
        tariffs = [float(r.tariff) for r in booking.rooms]
        gst_est = await svc.estimate_gst_in_amount(session, float(advance.amount), tariffs)
        receipt_html = await svc.build_receipt_html(
            session,
            title="Booking Advance Receipt",
            receipt_number=advance.receipt_number,
            guest_name=booking.guest.name if booking.guest else None,
            mobile=booking.guest.mobile if booking.guest else body.mobile,
            amount=float(advance.amount),
            stay_number=booking.booking_number,
            remarks=advance.remarks,
            collected_at=advance.collected_at,
            gst_amount=gst_est,
            guest_address=booking.guest.address if booking.guest else body.address,
            gst_inclusive=bool(getattr(settings, "gst_inclusive", True)),
        )
        adv_out = RoomBookingAdvanceOut(
            id=advance.id,
            amount=float(advance.amount),
            receipt_number=advance.receipt_number,
            collected_at=advance.collected_at,
            remarks=advance.remarks,
            payment_mode_id=advance.payment_mode_id,
        )
    return RoomBookingResponse(booking=_booking_out(booking), advance=adv_out, receipt_html=receipt_html)


@router.get("/bookings", response_model=list[RoomBookingOut])
async def list_room_bookings(
    status: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    q = select(RoomBooking).options(*_BOOKING_LOAD).order_by(RoomBooking.arrival_date.desc(), RoomBooking.created_at.desc()).limit(300)
    if status:
        q = q.where(RoomBooking.status == status)
    rows = (await session.execute(q)).scalars().all()
    stay_ids = [r.stay_id for r in rows if r.stay_id]
    stay_map: dict[str, str] = {}
    if stay_ids:
        stays = (await session.execute(select(Stay).where(Stay.id.in_(stay_ids)))).scalars().all()
        stay_map = {s.id: s.stay_number for s in stays}
    return [_booking_out(r, stay_map.get(r.stay_id) if r.stay_id else None) for r in rows]


@router.get("/bookings/{booking_id}", response_model=RoomBookingOut)
async def get_room_booking(
    booking_id: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    row = await _load_booking(session, booking_id)
    stay_number = None
    if row.stay_id:
        stay = await session.get(Stay, row.stay_id)
        stay_number = stay.stay_number if stay else None
    return _booking_out(row, stay_number)


@router.post("/bookings/{booking_id}/cancel", response_model=RoomBookingOut)
async def cancel_room_booking(
    booking_id: str, session: AsyncSession = Depends(get_session), _: User = Depends(get_current_user)
):
    try:
        await booking_svc.cancel_room_booking(session, booking_id)
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    return _booking_out(await _load_booking(session, booking_id))


@router.post("/bookings/{booking_id}/advance", response_model=RoomBookingResponse)
async def additional_booking_advance(
    booking_id: str,
    body: BookingAdvanceIn,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    try:
        adv = await booking_svc.collect_booking_advance(
            session,
            booking_id,
            body.amount,
            payment_mode_id=body.payment_mode_id,
            collected_by=user.full_name or user.email,
            remarks=body.remarks,
        )
        await session.commit()
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(400, str(exc)) from exc
    booking = await _load_booking(session, booking_id)
    settings = await svc.get_or_create_settings(session)
    tariffs = [float(r.tariff) for r in booking.rooms]
    gst_est = await svc.estimate_gst_in_amount(session, float(adv.amount), tariffs)
    receipt_html = await svc.build_receipt_html(
        session,
        title="Booking Advance Receipt",
        receipt_number=adv.receipt_number,
        guest_name=booking.guest.name if booking.guest else None,
        mobile=booking.guest.mobile if booking.guest else None,
        amount=float(adv.amount),
        stay_number=booking.booking_number,
        remarks=adv.remarks,
        collected_at=adv.collected_at,
        gst_amount=gst_est,
        guest_address=booking.guest.address if booking.guest else None,
        gst_inclusive=bool(getattr(settings, "gst_inclusive", True)),
    )
    return RoomBookingResponse(
        booking=_booking_out(booking),
        advance=RoomBookingAdvanceOut(
            id=adv.id,
            amount=float(adv.amount),
            receipt_number=adv.receipt_number,
            collected_at=adv.collected_at,
            remarks=adv.remarks,
            payment_mode_id=adv.payment_mode_id,
        ),
        receipt_html=receipt_html,
    )


@router.get("/room-availability", response_model=RoomAvailabilityOut)
async def room_availability(
    body: RoomAvailabilityRequest,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    try:
        conflicts, max_co = await booking_svc.availability_from_request(session, body)
        return RoomAvailabilityOut(
            ok=len(conflicts) == 0,
            conflicts=conflicts,
            max_checkout=max_co,
            message=conflicts[0].message if conflicts else "Available",
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/room-conflicts")
async def room_conflicts(
    room_id: str,
    from_date: date,
    from_time: time | None = None,
    to_date: date | None = None,
    to_time: time | None = None,
    exclude_booking_id: str | None = None,
    exclude_stay_id: str | None = None,
    session: AsyncSession = Depends(get_session),
    _: User = Depends(get_current_user),
):
    from datetime import date as date_cls, datetime

    to_date = to_date or date_cls.today()
    start = booking_svc.combine_dt(from_date, from_time)
    end = booking_svc.combine_dt(to_date, to_time, time(23, 59))
    try:
        hits = await booking_svc.find_room_conflicts(
            session,
            room_id,
            start,
            end,
            exclude_booking_id=exclude_booking_id,
            exclude_stay_id=exclude_stay_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"conflicts": hits}