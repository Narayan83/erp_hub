from uuid import uuid4

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from erp_core.database import Base
from modules.hospital.hms.models.base import TimestampMixin


class Taluk(Base, TimestampMixin):
    __tablename__ = "taluks"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    district_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("districts.id"),
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    district: Mapped["District"] = relationship("District")  # noqa: F821

    @property
    def district_name(self) -> str:
        district = self.__dict__.get("district")
        if district is None:
            return ""
        return str(district.name or "")
