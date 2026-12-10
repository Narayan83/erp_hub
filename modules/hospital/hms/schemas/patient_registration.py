from datetime import date, datetime

from pydantic import BaseModel, Field

from modules.hospital.hms.schemas.common import ORMModel


class PatientRegistrationCreate(BaseModel):
    patient_id: str = Field(..., min_length=1)
    doctor_id: str = Field(..., min_length=1)
    registration_date: date | None = None


class PatientRegistrationRead(ORMModel):
    id: str
    registration_no: str
    patient_id: str
    doctor_id: str
    registration_date: date
    patient_no: str
    patient_name: str
    village: str | None = None
    age: str | None = None
    gender: str | None = None
    doctor_name: str
    is_active: bool
    created_at: datetime
