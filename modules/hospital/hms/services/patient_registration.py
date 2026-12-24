from datetime import date

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.models.patient_registration import PatientRegistration
from modules.hospital.hms.repositories.doctor import DoctorRepository
from modules.hospital.hms.repositories.patient import PatientRepository
from modules.hospital.hms.repositories.patient_registration import PatientRegistrationRepository
from modules.hospital.hms.schemas.patient_registration import (
    PatientRegistrationCreate,
    PatientRegistrationRead,
)


class PatientRegistrationService:
    def __init__(self, session: AsyncSession):
        self.repo = PatientRegistrationRepository(session)
        self.patients = PatientRepository(session)
        self.doctors = DoctorRepository(session)

    def _to_read(self, row: PatientRegistration) -> PatientRegistrationRead:
        patient = row.patient
        doctor = row.doctor
        village = ""
        if patient is not None:
            village = (patient.contact_address1 or patient.village_code or "").strip()
        return PatientRegistrationRead(
            id=row.id,
            registration_no=row.registration_no,
            patient_id=row.patient_id,
            doctor_id=row.doctor_id,
            registration_date=row.registration_date,
            patient_no=patient.patient_no if patient is not None else "",
            patient_name=patient.full_name if patient is not None else "",
            village=village or None,
            age=patient.age if patient is not None else None,
            gender=patient.gender if patient is not None else None,
            doctor_name=doctor.full_name if doctor is not None else "",
            is_active=row.is_active,
            created_at=row.created_at,
        )

    async def list_registrations(
        self, date_from: date, date_to: date
    ) -> list[PatientRegistrationRead]:
        if date_from > date_to:
            date_from, date_to = date_to, date_from
        rows = await self.repo.list_between(date_from, date_to)
        return [self._to_read(row) for row in rows]

    async def create_registration(self, data: PatientRegistrationCreate) -> PatientRegistrationRead:
        patient = await self.patients.get_by_id(data.patient_id)
        if not patient or not patient.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
        doctor = await self.doctors.get_by_id(data.doctor_id)
        if not doctor or not doctor.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select a doctor")
        number = await self.repo.next_numeric_code(column=PatientRegistration.registration_no)
        row = PatientRegistration(
            registration_no=number,
            patient_id=patient.id,
            doctor_id=doctor.id,
            registration_date=data.registration_date or date.today(),
            is_active=True,
        )
        self.repo.session.add(row)
        await self.repo.session.flush()
        loaded = await self.repo.get_loaded(row.id)
        if loaded is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registration not found")
        return self._to_read(loaded)

    async def delete_registration(self, registration_id: str, user) -> None:
        row = await self.repo.get_loaded(registration_id)
        if row is None or not row.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registration not found")
        before = {"registration_no": row.registration_no, "patient_id": row.patient_id, "doctor_id": row.doctor_id}
        row.is_active = False
        await self.repo.session.flush()
        await record_audit(
            self.repo.session,
            user=user,
            action="DELETE",
            menu_code="registration",
            entity_type="patient_registration",
            entity_id=row.id,
            ref_no=row.registration_no,
            details={"before": before},
        )
