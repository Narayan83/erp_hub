from datetime import datetime

from pydantic import BaseModel, Field

from modules.hospital.hms.schemas.common import ORMModel, OptionalCode


class TalukRead(ORMModel):
    id: str
    code: str
    name: str
    district_id: str
    district_name: str = ""
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TalukCreate(BaseModel):
    code: OptionalCode = None
    name: str = Field(..., min_length=1, max_length=150)
    district_id: str = Field(..., min_length=1)
    is_active: bool = True


class TalukUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=150)
    district_id: str | None = Field(None, min_length=1)
    is_active: bool | None = None
