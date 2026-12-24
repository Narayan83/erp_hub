"""Pydantic schemas for lodge / hotel operations."""
from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from pydantic import BaseModel, Field


class RoomTypeIn(BaseModel):
    code: str
    name: str
    base_tariff: float = 0  # Non-AC
    ac_tariff: float = 0  # AC
    description: str | None = None
    sort_order: int = 0
    is_active: bool = True


class RoomTypeOut(RoomTypeIn):
    id: str

    model_config = {"from_attributes": True}


class RoomIn(BaseModel):
    room_number: str
    floor: str | None = None
    room_type_id: str
    status: str = "vacant"
    notes: str | None = None
    sort_order: int = 0
    is_active: bool = True


class RoomOut(BaseModel):
    id: str
    room_number: str
    floor: str | None = None
    room_type_id: str
    room_type_name: str | None = None
    base_tariff: float = 0  # Non-AC
    ac_tariff: float = 0
    status: str
    notes: str | None = None
    sort_order: int = 0
    is_active: bool = True
    guest_name: str | None = None
    guest_mobile: str | None = None
    stay_id: str | None = None
    stay_number: str | None = None
    next_booking_id: str | None = None
    next_booking_number: str | None = None
    next_booking_start: str | None = None
    next_booking_guest: str | None = None

    model_config = {"from_attributes": True}


class RoomStatusUpdate(BaseModel):
    status: str


class GstSlabIn(BaseModel):
    apply_to: str = "room"  # room | party_hall
    min_amount: float = 0
    max_amount: float | None = None
    gst_percent: float = 0
    sort_order: int = 0
    is_active: bool = True


class GstSlabOut(GstSlabIn):
    id: str

    model_config = {"from_attributes": True}


class LodgeSettingsIn(BaseModel):
    food_recalculate_gst: bool = False
    food_gst_percent: float = 5
    extra_bed_default_rate: float = 300
    checkout_time: str = "12:00"
    billing_cycle: str = "24h"  # 24h | 12h
    gst_inclusive: bool = True  # tariffs inclusive of GST (extract, don't add on top)
    # e.g. C:\Users\Hegde\Pictures — where Color Scan saves JPEGs
    scan_pictures_path: str | None = None


class LodgeSettingsOut(LodgeSettingsIn):
    id: str
    code: str = "MAIN"

    model_config = {"from_attributes": True}


class GuestOut(BaseModel):
    id: str
    mobile: str
    name: str | None = None
    address: str | None = None
    id_card_number: str | None = None
    email: str | None = None
    photo_path: str | None = None
    id_proof_path: str | None = None
    photo_url: str | None = None
    id_proof_url: str | None = None

    model_config = {"from_attributes": True}


class GuestUpdate(BaseModel):
    name: str | None = None
    address: str | None = None
    id_card_number: str | None = None
    email: str | None = None


class GuestEnsure(BaseModel):
    """Create guest by mobile if missing (so documents can be attached before check-in)."""

    mobile: str = Field(..., min_length=5, max_length=20)
    name: str | None = None
    address: str | None = None
    id_card_number: str | None = None
    email: str | None = None


class CheckInRoomItem(BaseModel):
    room_id: str
    tariff: float | None = None
    is_ac: bool = False


class CheckInRequest(BaseModel):
    mobile: str = Field(..., min_length=5, max_length=20)
    name: str | None = None
    address: str | None = None
    id_card_number: str | None = None
    email: str | None = None
    booked_by: str | None = None
    arrival_date: date
    arrival_time: time | None = None
    expected_checkout_date: date | None = None
    expected_checkout_time: time | None = None
    number_of_guests: int = 1
    number_of_adults: int = Field(1, ge=1)
    number_of_children: int = Field(0, ge=0)
    rooms: list[CheckInRoomItem] = Field(..., min_length=1)
    advance_amount: float = 0
    payment_mode_id: str | None = None
    notes: str | None = None
    booking_id: str | None = None


class StayRoomOut(BaseModel):
    id: str
    room_id: str
    room_number: str | None = None
    room_type_name: str | None = None
    from_date: date
    to_date: date | None = None
    tariff: float
    is_ac: bool = False
    is_active: bool
    allocation_type: str = "primary"
    notes: str | None = None

    model_config = {"from_attributes": True}


class StayAdvanceOut(BaseModel):
    id: str
    amount: float
    receipt_number: str
    collected_at: datetime
    remarks: str | None = None
    payment_mode_id: str | None = None

    model_config = {"from_attributes": True}


class StayOut(BaseModel):
    id: str
    stay_number: str
    guest_id: str
    guest: GuestOut | None = None
    booked_by: str | None = None
    email: str | None = None
    arrival_date: date
    arrival_time: time | None = None
    number_of_guests: int
    number_of_adults: int
    number_of_children: int = 0
    status: str
    final_bill_done: bool
    checkout_date: date | None = None
    expected_checkout_date: date | None = None
    expected_checkout_time: time | None = None
    notes: str | None = None
    room_charges: float = 0
    extra_bed_charges: float = 0
    food_charges: float = 0
    party_hall_charges: float = 0
    gst_amount: float = 0
    total_amount: float = 0
    advance_total: float = 0
    balance_amount: float = 0
    bill_number: str | None = None
    rooms: list[StayRoomOut] = []
    advances: list[StayAdvanceOut] = []

    model_config = {"from_attributes": True}


class CheckInResponse(BaseModel):
    stay: StayOut
    advance: StayAdvanceOut | None = None
    receipt_html: str | None = None


class AdditionalAdvanceRequest(BaseModel):
    stay_id: str
    amount: float = Field(..., gt=0)
    payment_mode_id: str | None = None
    remarks: str | None = None


class BookingAdvanceIn(BaseModel):
    amount: float = Field(..., gt=0)
    payment_mode_id: str | None = None
    remarks: str | None = None


class RoomChangeRequest(BaseModel):
    """Swap room without tariff period change (e.g. dirty room)."""

    stay_room_id: str
    new_room_id: str
    notes: str | None = None


class RoomShiftRequest(BaseModel):
    """Shift to another room type/tariff from a date — billed separately by period."""

    stay_room_id: str
    new_room_id: str
    shift_date: date
    new_tariff: float | None = None
    notes: str | None = None


class RoomCloseRequest(BaseModel):
    """Close one or more rooms without final bill (other rooms may stay open)."""

    stay_room_id: str | None = None
    stay_room_ids: list[str] = []
    close_date: date | None = None
    notes: str | None = None


class ExtraBedIn(BaseModel):
    stay_id: str
    stay_room_id: str | None = None
    room_id: str | None = None
    entry_date: date
    quantity: int = 1
    rate: float
    remarks: str | None = None


class ExtraBedOut(ExtraBedIn):
    id: str
    amount: float

    model_config = {"from_attributes": True}


class FoodBillIn(BaseModel):
    stay_id: str
    bill_date: date
    description: str | None = None
    amount: float
    gst_included: bool = False
    gst_amount: float = 0
    apply_gst: bool = True  # False for direct food on final bill


class FoodBillOut(FoodBillIn):
    id: str
    total_amount: float

    model_config = {"from_attributes": True}


class PartyHallIn(BaseModel):
    code: str
    name: str
    base_tariff: float = 0
    capacity: int = 50
    description: str | None = None
    is_active: bool = True


class PartyHallOut(PartyHallIn):
    id: str

    model_config = {"from_attributes": True}


class PartyHallBookingIn(BaseModel):
    party_hall_id: str
    stay_id: str | None = None
    guest_name: str
    mobile: str | None = None
    event_date: date
    from_time: time | None = None
    to_time: time | None = None
    tariff: float | None = None
    advance_amount: float = 0
    remarks: str | None = None


class PartyHallBookingOut(BaseModel):
    id: str
    booking_number: str
    party_hall_id: str
    party_hall_name: str | None = None
    stay_id: str | None = None
    guest_name: str
    mobile: str | None = None
    event_date: date
    from_time: time | None = None
    to_time: time | None = None
    tariff: float
    gst_amount: float
    total_amount: float
    advance_amount: float
    balance_amount: float
    status: str
    remarks: str | None = None

    model_config = {"from_attributes": True}


class ProductIn(BaseModel):
    code: str
    name: str
    hsn_code: str | None = None
    rate: float = 0
    gst_percent: float = 0
    sort_order: int = 0
    is_active: bool = True


class ProductOut(ProductIn):
    id: str

    model_config = {"from_attributes": True}


class FinalBillPreview(BaseModel):
    stay_id: str
    stay_number: str
    guest_name: str | None = None
    guest_mobile: str | None = None
    guest_address: str | None = None
    guest_id: str | None = None
    room_lines: list[dict[str, Any]]
    extra_bed_lines: list[dict[str, Any]] = []
    food_lines: list[dict[str, Any]] = []
    room_charges: float
    extra_bed_charges: float
    extra_bed_gst: float = 0
    food_charges: float
    food_gst: float = 0
    party_hall_charges: float
    gst_amount: float
    subtotal: float
    total_amount: float
    advance_total: float
    balance_amount: float
    gst_breakdown: list[dict[str, Any]] = []
    company: dict[str, Any] | None = None
    checkout_time: str | None = None
    bill_number: str | None = None
    final_bill_done: bool = False
    is_direct: bool = False
    gst_mode: str = "cgst_sgst"
    cgst_amount: float = 0
    sgst_amount: float = 0
    igst_amount: float = 0
    billing_cycle: str = "24h"
    gst_inclusive: bool = True


class FinalBillRoomLineIn(BaseModel):
    stay_room_id: str
    tariff: float | None = None
    from_date: date | None = None
    to_date: date | None = None


class FinalBillRequest(BaseModel):
    stay_id: str
    checkout_date: date | None = None
    checkout_time: time | None = None
    payment_mode_id: str | None = None
    remarks: str | None = None
    guest_name: str | None = None
    guest_address: str | None = None
    gst_mode: str = "cgst_sgst"  # cgst_sgst | igst
    room_lines: list[FinalBillRoomLineIn] = []


class StayRoomUpdate(BaseModel):
    tariff: float | None = None
    from_date: date | None = None
    to_date: date | None = None


class DirectBillRoom(BaseModel):
    room_id: str
    tariff: float | None = None
    from_date: date | None = None
    to_date: date | None = None
    is_ac: bool = False


class DirectBillFood(BaseModel):
    description: str | None = None
    amount: float
    bill_date: date | None = None
    apply_gst: bool = False


class DirectBillExtraBed(BaseModel):
    room_id: str | None = None
    quantity: int = 1
    rate: float
    entry_date: date | None = None
    remarks: str | None = None


class DirectFinalBillRequest(BaseModel):
    mobile: str = Field(..., min_length=5)
    name: str | None = None
    address: str | None = None
    arrival_date: date | None = None
    checkout_date: date | None = None
    checkout_time: time | None = None
    rooms: list[DirectBillRoom] = []
    food_items: list[DirectBillFood] = []
    extra_beds: list[DirectBillExtraBed] = []
    finalize: bool = True


class DashboardRoomStats(BaseModel):
    total: int = 0
    vacant: int = 0
    occupied: int = 0
    cleaning: int = 0
    maintenance: int = 0
    today_checkins: int = 0
    today_checkouts: int = 0
    today_collection: float = 0
    open_stays: int = 0
    occupancy_pct: float = 0


class RoomBookingRoomItem(BaseModel):
    room_id: str
    tariff: float | None = None
    is_ac: bool = False


class RoomBookingIn(BaseModel):
    mobile: str = Field(..., min_length=5, max_length=20)
    name: str | None = None
    address: str | None = None
    id_card_number: str | None = None
    email: str | None = None
    booked_by: str | None = None
    arrival_date: date
    arrival_time: time | None = None
    departure_date: date
    departure_time: time | None = None
    number_of_guests: int = 1
    number_of_adults: int = Field(1, ge=1)
    number_of_children: int = Field(0, ge=0)
    rooms: list[RoomBookingRoomItem] = Field(..., min_length=1)
    advance_amount: float = 0
    payment_mode_id: str | None = None
    notes: str | None = None


class RoomBookingRoomOut(BaseModel):
    id: str
    room_id: str
    room_number: str | None = None
    room_type_name: str | None = None
    tariff: float
    is_ac: bool = False

    model_config = {"from_attributes": True}


class RoomBookingAdvanceOut(BaseModel):
    id: str
    amount: float
    receipt_number: str
    collected_at: datetime
    remarks: str | None = None
    payment_mode_id: str | None = None

    model_config = {"from_attributes": True}


class RoomBookingOut(BaseModel):
    id: str
    booking_number: str
    guest_id: str
    guest: GuestOut | None = None
    booked_by: str | None = None
    email: str | None = None
    arrival_date: date
    arrival_time: time | None = None
    departure_date: date
    departure_time: time | None = None
    number_of_guests: int
    number_of_adults: int
    number_of_children: int = 0
    status: str
    notes: str | None = None
    stay_id: str | None = None
    stay_number: str | None = None
    advance_total: float = 0
    rooms: list[RoomBookingRoomOut] = []
    advances: list[RoomBookingAdvanceOut] = []

    model_config = {"from_attributes": True}


class RoomBookingResponse(BaseModel):
    booking: RoomBookingOut
    advance: RoomBookingAdvanceOut | None = None
    receipt_html: str | None = None


class RoomConflictHit(BaseModel):
    room_id: str
    room_number: str | None = None
    kind: str  # booking | stay
    ref: str
    guest_name: str | None = None
    start: datetime
    end: datetime
    message: str


class RoomAvailabilityRequest(BaseModel):
    room_ids: list[str]
    from_date: date
    from_time: time | None = None
    to_date: date
    to_time: time | None = None
    exclude_booking_id: str | None = None
    exclude_stay_id: str | None = None


class RoomAvailabilityOut(BaseModel):
    ok: bool
    conflicts: list[RoomConflictHit] = []
    max_checkout: datetime | None = None
    message: str | None = None


class ScannerAcquireIn(BaseModel):
    device_id: str | None = None