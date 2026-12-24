"""Lodge / hotel domain models: rooms, guests, stays, billing extras."""
from __future__ import annotations

from datetime import date, datetime, time
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from erp_core.database import Base
from erp_core.models.base import TimestampMixin


def _pk() -> Mapped[str]:
    return mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))


# Room status: vacant | occupied | cleaning | maintenance
ROOM_STATUS_VACANT = "vacant"
ROOM_STATUS_OCCUPIED = "occupied"
ROOM_STATUS_CLEANING = "cleaning"
ROOM_STATUS_MAINTENANCE = "maintenance"

STAY_STATUS_OPEN = "open"
STAY_STATUS_CLOSED = "closed"

BOOKING_STATUS_BOOKED = "booked"
BOOKING_STATUS_CHECKED_IN = "checked_in"
BOOKING_STATUS_CANCELLED = "cancelled"


class RoomType(Base, TimestampMixin):
    __tablename__ = "room_types"

    id: Mapped[str] = _pk()
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    base_tariff: Mapped[float] = mapped_column(Numeric(14, 2), default=0)  # Non-AC rate
    ac_tariff: Mapped[float] = mapped_column(Numeric(14, 2), default=0)  # AC rate
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    rooms: Mapped[list["Room"]] = relationship("Room", back_populates="room_type")


class Room(Base, TimestampMixin):
    __tablename__ = "rooms"

    id: Mapped[str] = _pk()
    room_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    floor: Mapped[str | None] = mapped_column(String(30), nullable=True)
    room_type_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("room_types.id"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default=ROOM_STATUS_VACANT, index=True)
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    room_type: Mapped["RoomType"] = relationship("RoomType", back_populates="rooms")


class GstSlab(Base, TimestampMixin):
    """GST slab by tariff amount band — applies to rooms or party hall."""

    __tablename__ = "gst_slabs"

    id: Mapped[str] = _pk()
    apply_to: Mapped[str] = mapped_column(String(20), default="room", index=True)  # room | party_hall
    min_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    max_amount: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)  # null = no upper
    gst_percent: Mapped[float] = mapped_column(Numeric(6, 2), default=0)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class LodgeSettings(Base, TimestampMixin):
    """Singleton settings for lodge billing behaviour."""

    __tablename__ = "lodge_settings"

    id: Mapped[str] = _pk()
    code: Mapped[str] = mapped_column(String(20), unique=True, default="MAIN")
    # If True, GST is recalculated on food amount in final bill even if food already had GST
    food_recalculate_gst: Mapped[bool] = mapped_column(Boolean, default=False)
    food_gst_percent: Mapped[float] = mapped_column(Numeric(6, 2), default=5)
    extra_bed_default_rate: Mapped[float] = mapped_column(Numeric(14, 2), default=300)
    checkout_time: Mapped[str] = mapped_column(String(10), default="12:00")
    # 24h = calendar night billing; 12h = charge per 12-hour block from check-in time
    billing_cycle: Mapped[str] = mapped_column(String(10), default="24h")
    # If True (default): room/extra-bed/party tariffs already include GST — extract for invoice
    gst_inclusive: Mapped[bool] = mapped_column(Boolean, default=True)
    # Folder where Canon Color Scan / MF Toolbox saves JPEGs (per lodge PC)
    scan_pictures_path: Mapped[str | None] = mapped_column(String(500), nullable=True)


class Guest(Base, TimestampMixin):
    __tablename__ = "guests"

    id: Mapped[str] = _pk()
    mobile: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    id_card_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    photo_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    id_proof_path: Mapped[str | None] = mapped_column(String(400), nullable=True)


class Stay(Base, TimestampMixin):
    """A check-in group — one guest booking that may span multiple rooms."""

    __tablename__ = "stays"

    id: Mapped[str] = _pk()
    stay_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    guest_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("guests.id"), index=True)
    booked_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    arrival_date: Mapped[date] = mapped_column(Date, nullable=False)
    arrival_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    number_of_guests: Mapped[int] = mapped_column(Integer, default=1)
    number_of_adults: Mapped[int] = mapped_column(Integer, default=1)
    number_of_children: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default=STAY_STATUS_OPEN, index=True)
    final_bill_done: Mapped[bool] = mapped_column(Boolean, default=False)
    checkout_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    checkout_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    expected_checkout_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expected_checkout_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # walk-in / direct bill (no prior check-in stay flow)
    is_direct: Mapped[bool] = mapped_column(Boolean, default=False)

    # Final bill snapshot
    room_charges: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    extra_bed_charges: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    food_charges: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    party_hall_charges: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    gst_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    advance_total: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    balance_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    bill_number: Mapped[str | None] = mapped_column(String(30), nullable=True, unique=True)
    # cgst_sgst (default) | igst
    gst_mode: Mapped[str] = mapped_column(String(20), default="cgst_sgst")

    guest: Mapped["Guest"] = relationship("Guest")
    rooms: Mapped[list["StayRoom"]] = relationship(
        "StayRoom", back_populates="stay", cascade="all, delete-orphan"
    )
    advances: Mapped[list["StayAdvance"]] = relationship(
        "StayAdvance", back_populates="stay", cascade="all, delete-orphan"
    )
    food_bills: Mapped[list["FoodBill"]] = relationship(
        "FoodBill", back_populates="stay", cascade="all, delete-orphan"
    )
    extra_beds: Mapped[list["ExtraBed"]] = relationship(
        "ExtraBed", back_populates="stay", cascade="all, delete-orphan"
    )


class StayRoom(Base, TimestampMixin):
    """Room allocation within a stay. Supports period segments for room shifting."""

    __tablename__ = "stay_rooms"

    id: Mapped[str] = _pk()
    stay_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("stays.id", ondelete="CASCADE"), index=True
    )
    room_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("rooms.id"), index=True)
    from_date: Mapped[date] = mapped_column(Date, nullable=False)
    to_date: Mapped[date | None] = mapped_column(Date, nullable=True)  # null while active
    tariff: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    is_ac: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # change = dirty swap; shift = tariff period change
    allocation_type: Mapped[str] = mapped_column(String(20), default="primary")  # primary|change|shift
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)

    stay: Mapped["Stay"] = relationship("Stay", back_populates="rooms")
    room: Mapped["Room"] = relationship("Room")


class StayAdvance(Base, TimestampMixin):
    __tablename__ = "stay_advances"

    id: Mapped[str] = _pk()
    stay_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("stays.id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    payment_mode_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("payment_modes.id"), nullable=True
    )
    receipt_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    remarks: Mapped[str | None] = mapped_column(String(300), nullable=True)
    collected_by: Mapped[str | None] = mapped_column(String(200), nullable=True)

    stay: Mapped["Stay"] = relationship("Stay", back_populates="advances")


class ExtraBed(Base, TimestampMixin):
    __tablename__ = "extra_beds"

    id: Mapped[str] = _pk()
    stay_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("stays.id", ondelete="CASCADE"), index=True
    )
    stay_room_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("stay_rooms.id"), nullable=True
    )
    room_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("rooms.id"), nullable=True)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    rate: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    remarks: Mapped[str | None] = mapped_column(String(300), nullable=True)

    stay: Mapped["Stay"] = relationship("Stay", back_populates="extra_beds")


class FoodBill(Base, TimestampMixin):
    __tablename__ = "food_bills"

    id: Mapped[str] = _pk()
    stay_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("stays.id", ondelete="CASCADE"), index=True
    )
    bill_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str | None] = mapped_column(String(400), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    gst_included: Mapped[bool] = mapped_column(Boolean, default=False)
    gst_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    # False for direct food on final bill — skip GST
    apply_gst: Mapped[bool] = mapped_column(Boolean, default=True)

    stay: Mapped["Stay"] = relationship("Stay", back_populates="food_bills")


class Product(Base, TimestampMixin):
    """Sellable / billable item (minibar, food, amenity, service)."""

    __tablename__ = "products"

    id: Mapped[str] = _pk()
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    hsn_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    rate: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    gst_percent: Mapped[float] = mapped_column(Numeric(6, 2), default=0)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class PartyHall(Base, TimestampMixin):
    __tablename__ = "party_halls"

    id: Mapped[str] = _pk()
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    base_tariff: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    capacity: Mapped[int] = mapped_column(Integer, default=50)
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class PartyHallBooking(Base, TimestampMixin):
    __tablename__ = "party_hall_bookings"

    id: Mapped[str] = _pk()
    booking_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    party_hall_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("party_halls.id"), index=True
    )
    stay_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("stays.id"), nullable=True, index=True
    )
    guest_name: Mapped[str] = mapped_column(String(200), nullable=False)
    mobile: Mapped[str | None] = mapped_column(String(20), nullable=True)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    from_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    to_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    tariff: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    gst_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    advance_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    balance_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    status: Mapped[str] = mapped_column(String(20), default="booked")  # booked|billed|cancelled
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    party_hall: Mapped["PartyHall"] = relationship("PartyHall")


class RoomBooking(Base, TimestampMixin):
    """Future-date room reservation. Converted to a stay on check-in."""

    __tablename__ = "room_bookings"

    id: Mapped[str] = _pk()
    booking_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    guest_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("guests.id"), index=True)
    booked_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    arrival_date: Mapped[date] = mapped_column(Date, nullable=False)
    arrival_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    departure_date: Mapped[date] = mapped_column(Date, nullable=False)
    departure_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    number_of_guests: Mapped[int] = mapped_column(Integer, default=1)
    number_of_adults: Mapped[int] = mapped_column(Integer, default=1)
    number_of_children: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default=BOOKING_STATUS_BOOKED, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    stay_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("stays.id"), nullable=True, index=True
    )
    advance_total: Mapped[float] = mapped_column(Numeric(14, 2), default=0)

    guest: Mapped["Guest"] = relationship("Guest")
    rooms: Mapped[list["RoomBookingRoom"]] = relationship(
        "RoomBookingRoom", back_populates="booking", cascade="all, delete-orphan"
    )
    advances: Mapped[list["RoomBookingAdvance"]] = relationship(
        "RoomBookingAdvance", back_populates="booking", cascade="all, delete-orphan"
    )


class RoomBookingRoom(Base, TimestampMixin):
    __tablename__ = "room_booking_rooms"

    id: Mapped[str] = _pk()
    booking_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("room_bookings.id", ondelete="CASCADE"), index=True
    )
    room_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("rooms.id"), index=True)
    tariff: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    is_ac: Mapped[bool] = mapped_column(Boolean, default=False)

    booking: Mapped["RoomBooking"] = relationship("RoomBooking", back_populates="rooms")
    room: Mapped["Room"] = relationship("Room")


class RoomBookingAdvance(Base, TimestampMixin):
    __tablename__ = "room_booking_advances"

    id: Mapped[str] = _pk()
    booking_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("room_bookings.id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    payment_mode_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("payment_modes.id"), nullable=True
    )
    receipt_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    remarks: Mapped[str | None] = mapped_column(String(300), nullable=True)
    collected_by: Mapped[str | None] = mapped_column(String(200), nullable=True)

    booking: Mapped["RoomBooking"] = relationship("RoomBooking", back_populates="advances")


__all__ = [
    "ROOM_STATUS_VACANT",
    "ROOM_STATUS_OCCUPIED",
    "ROOM_STATUS_CLEANING",
    "ROOM_STATUS_MAINTENANCE",
    "STAY_STATUS_OPEN",
    "STAY_STATUS_CLOSED",
    "BOOKING_STATUS_BOOKED",
    "BOOKING_STATUS_CHECKED_IN",
    "BOOKING_STATUS_CANCELLED",
    "RoomType",
    "Room",
    "GstSlab",
    "LodgeSettings",
    "Guest",
    "Stay",
    "StayRoom",
    "StayAdvance",
    "ExtraBed",
    "FoodBill",
    "PartyHall",
    "PartyHallBooking",
    "Product",
    "RoomBooking",
    "RoomBookingRoom",
    "RoomBookingAdvance",
]