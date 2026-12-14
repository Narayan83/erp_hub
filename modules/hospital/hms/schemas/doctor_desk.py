from datetime import date, datetime

from pydantic import BaseModel


class DoctorDeskPatientRead(BaseModel):
    row_id: str
    visit_date: date
    reference_no: str
    bill_no: str | None = None
    source: str
    patient_id: str | None = None
    patient_no: str | None = None
    patient_name: str
    age: str | None = None
    gender: str | None = None
    record_count: int = 0
    doctor_id: str | None = None
    doctor_name: str | None = None
    opd_bill_id: str | None = None
    single_service_bill_id: str | None = None
    created_at: datetime | None = None


class DoctorDeskRead(BaseModel):
    is_doctor: bool
    doctor_id: str | None = None
    doctor_name: str | None = None
    patients: list[DoctorDeskPatientRead]
