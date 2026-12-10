from datetime import datetime

from pydantic import BaseModel, Field

from modules.hospital.hms.schemas.common import ORMModel, OptionalCode


class DistrictRead(ORMModel):
    id: str
    code: str
    name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DistrictCreate(BaseModel):
    code: OptionalCode = None
    name: str = Field(..., min_length=1, max_length=150)
    is_active: bool = True


class DistrictUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=150)
    is_active: bool | None = None
