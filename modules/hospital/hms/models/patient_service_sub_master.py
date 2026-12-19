from datetime import date
from uuid import uuid4

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from erp_core.database import Base
from modules.hospital.hms.models.base import TimestampMixin


class PatientServiceSubMaster(Base, TimestampMixin):
    """Sub service tied to a patient service master (e.g. Consultation → General, Specialist)."""

    __tablename__ = "patient_service_sub_masters"
    __table_args__ = (
        UniqueConstraint("service_id", "code", name="uq_service_sub_code"),
        UniqueConstraint("service_id", "name", name="uq_service_sub_name"),
    )

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4())
    )
    service_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("patient_service_masters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    rate: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    service_charge: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    close_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    service: Mapped["PatientServiceMaster"] = relationship("PatientServiceMaster")
