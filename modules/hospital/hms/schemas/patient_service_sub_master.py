from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from modules.hospital.hms.schemas.common import ORMModel


class PatientServiceSubMasterBase(BaseModel):
    service_id: str = Field(..., min_length=1)
    code: str = Field(default="", max_length=30)
    name: str = Field(..., min_length=1, max_length=200)
    rate: Decimal = Field(default=Decimal("0"), ge=0)
    service_charge: Decimal = Field(default=Decimal("0"), ge=0)
    close_date: date | None = None
    is_active: bool = True

    @field_validator("code", "name", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def validate_close_date(self) -> "PatientServiceSubMasterBase":
        if not self.is_active and not self.close_date:
            raise ValueError("Close date is required when status is closed")
        if self.is_active:
            self.close_date = None
        return self


class PatientServiceSubMasterCreate(PatientServiceSubMasterBase):
    pass


class PatientServiceSubMasterUpdate(BaseModel):
    code: str | None = Field(default=None, max_length=30)
    name: str | None = Field(None, min_length=1, max_length=200)
    rate: Decimal | None = Field(None, ge=0)
    service_charge: Decimal | None = Field(None, ge=0)
    close_date: date | None = None
    is_active: bool | None = None

    @field_validator("code", "name", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def validate_close_date(self) -> "PatientServiceSubMasterUpdate":
        is_active = self.is_active
        if is_active is False and not self.close_date:
            raise ValueError("Close date is required when status is closed")
        if is_active is not False:
            self.close_date = None
        return self


class PatientServiceSubMasterRead(ORMModel):
    id: str
    service_id: str
    service_code: str | None = None
    service_name: str | None = None
    code: str
    name: str
    rate: Decimal
    service_charge: Decimal
    close_date: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @field_validator("rate", "service_charge", mode="before")
    @classmethod
    def coerce_decimal(cls, value: object) -> object:
        if value is not None and not isinstance(value, Decimal):
            return Decimal(str(value))
        return value
