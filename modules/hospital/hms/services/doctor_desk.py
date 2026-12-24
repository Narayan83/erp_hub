from datetime import date, datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from fastapi import HTTPException, status

from modules.hospital.hms.models.doctor import Doctor
from modules.hospital.hms.models.opd_bill import OpdBill
from modules.hospital.hms.models.opd_token import OpdToken
from modules.hospital.hms.models.patient import Patient
from modules.hospital.hms.models.patient_document import PatientDocument
from modules.hospital.hms.models.patient_registration import PatientRegistration
from modules.hospital.hms.models.single_service_opd import SingleServiceOpdBill
from modules.hospital.hms.models.user import User
from modules.hospital.hms.schemas.doctor_desk import DoctorDeskPatientRead, DoctorDeskRead
from modules.hospital.hms.services.doctor_scope import is_doctor_login, linked_doctor_id


def _patient_name(patient: Patient | None) -> str:
    if not patient:
        return ""
    return " ".join(part for part in (patient.first_name, patient.middle_name, patient.last_name) if part)


def desk_sort_key(visit_date: date, created_at: datetime | None) -> tuple[int, float]:
    stamp = created_at or datetime.min.replace(tzinfo=timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return (visit_date.toordinal(), stamp.timestamp())


class DoctorDeskService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def patient_on_desk(self, *, doctor_id: str, patient_id: str) -> bool:
        token_id = await self.session.scalar(
            select(OpdToken.id)
            .where(
                OpdToken.doctor_id == doctor_id,
                OpdToken.patient_id == patient_id,
                OpdToken.is_active.is_(True),
            )
            .limit(1)
        )
        if token_id:
            return True
        bill_id = await self.session.scalar(
            select(SingleServiceOpdBill.id)
            .where(
                SingleServiceOpdBill.doctor_id == doctor_id,
                SingleServiceOpdBill.patient_id == patient_id,
                SingleServiceOpdBill.is_active.is_(True),
            )
            .limit(1)
        )
        if bill_id:
            return True
        reg_id = await self.session.scalar(
            select(PatientRegistration.id)
            .where(
                PatientRegistration.doctor_id == doctor_id,
                PatientRegistration.patient_id == patient_id,
                PatientRegistration.is_active.is_(True),
            )
            .limit(1)
        )
        return reg_id is not None

    async def list_patients(
        self,
        *,
        user: User,
        date_from: date | None,
        date_to: date | None,
        token_session: str | None,
        doctor_id: str | None,
        query: str | None,
    ) -> DoctorDeskRead:
        start, end = _date_range(date_from, date_to)
        # Doctor logins ignore any doctor id in the request.
        linked = linked_doctor_id(user)
        doctor_login = is_doctor_login(user)
        effective_doctor = linked if doctor_login else doctor_id

        rows = await self._opd_rows(
            start=start,
            end=end,
            token_session=token_session,
            doctor_id=effective_doctor,
            query=query,
        )
        if not token_session:
            rows.extend(
                await self._single_service_rows(
                    start=start,
                    end=end,
                    doctor_id=effective_doctor,
                    query=query,
                )
            )
        rows.extend(
            await self._registration_rows(
                start=start,
                end=end,
                doctor_id=effective_doctor,
                query=query,
            )
        )
        counts = await self._record_counts([row.patient_id for row in rows if row.patient_id])
        for row in rows:
            if row.patient_id:
                row.record_count = counts.get(row.patient_id, 0)
        rows.sort(key=lambda row: desk_sort_key(row.visit_date, row.created_at), reverse=True)

        doctor_name = None
        if effective_doctor:
            doctor = await self.session.get(Doctor, effective_doctor)
            if doctor:
                doctor_name = doctor.full_name
        return DoctorDeskRead(
            is_doctor=doctor_login,
            doctor_id=effective_doctor if doctor_login else doctor_id,
            doctor_name=doctor_name if doctor_login or doctor_id else None,
            patients=rows,
        )

    async def _opd_rows(
        self,
        *,
        start: date,
        end: date,
        token_session: str | None,
        doctor_id: str | None,
        query: str | None,
    ) -> list[DoctorDeskPatientRead]:
        stmt = (
            select(OpdToken)
            .options(
                selectinload(OpdToken.patient),
                selectinload(OpdToken.doctor),
                selectinload(OpdToken.bill),
            )
            .outerjoin(OpdBill, OpdToken.bill_id == OpdBill.id)
            .where(
                OpdToken.is_active.is_(True),
                OpdToken.token_date >= start,
                OpdToken.token_date <= end,
                or_(OpdToken.bill_id.is_(None), OpdBill.is_active.is_(True)),
            )
        )
        if doctor_id:
            stmt = stmt.where(OpdToken.doctor_id == doctor_id)
        if token_session:
            stmt = stmt.where(OpdToken.token_session == token_session)
        if query and query.strip():
            stmt = stmt.join(Patient, OpdToken.patient_id == Patient.id).where(_name_filter(query))
        result = await self.session.execute(stmt)
        rows: list[DoctorDeskPatientRead] = []
        for token in result.scalars().unique().all():
            patient = token.patient
            bill_no = token.bill_no or (token.bill.bill_no if token.bill else None)
            rows.append(
                DoctorDeskPatientRead(
                    row_id=token.id,
                    visit_date=token.token_date,
                    reference_no=str(token.token_number),
                    bill_no=bill_no,
                    source="OPD",
                    patient_id=token.patient_id,
                    patient_no=patient.patient_no if patient else None,
                    patient_name=_patient_name(patient),
                    age=patient.age if patient else None,
                    gender=patient.gender if patient else None,
                    doctor_id=token.doctor_id,
                    doctor_name=token.doctor.full_name if token.doctor else None,
                    opd_bill_id=token.bill_id,
                    created_at=token.created_at,
                )
            )
        return rows

    async def _single_service_rows(
        self,
        *,
        start: date,
        end: date,
        doctor_id: str | None,
        query: str | None,
    ) -> list[DoctorDeskPatientRead]:
        stmt = (
            select(SingleServiceOpdBill)
            .options(
                selectinload(SingleServiceOpdBill.patient),
                selectinload(SingleServiceOpdBill.doctor),
            )
            .where(
                SingleServiceOpdBill.is_active.is_(True),
                SingleServiceOpdBill.bill_date >= start,
                SingleServiceOpdBill.bill_date <= end,
            )
        )
        if doctor_id:
            stmt = stmt.where(SingleServiceOpdBill.doctor_id == doctor_id)
        if query and query.strip():
            like = f"%{query.strip()}%"
            stmt = stmt.outerjoin(Patient, SingleServiceOpdBill.patient_id == Patient.id).where(
                or_(
                    SingleServiceOpdBill.patient_name.ilike(like),
                    SingleServiceOpdBill.patient_no.ilike(like),
                    _name_filter(query),
                )
            )
        result = await self.session.execute(stmt)
        rows: list[DoctorDeskPatientRead] = []
        for bill in result.scalars().unique().all():
            patient = bill.patient
            rows.append(
                DoctorDeskPatientRead(
                    row_id=bill.id,
                    visit_date=bill.bill_date,
                    reference_no=bill.bill_no,
                    bill_no=bill.bill_no,
                    source="Single Service",
                    patient_id=bill.patient_id,
                    patient_no=patient.patient_no if patient else bill.patient_no,
                    patient_name=_patient_name(patient) or bill.patient_name,
                    age=patient.age if patient else None,
                    gender=patient.gender if patient else None,
                    doctor_id=bill.doctor_id,
                    doctor_name=bill.doctor.full_name if bill.doctor else None,
                    single_service_bill_id=bill.id,
                    created_at=bill.created_at,
                )
            )
        return rows

    async def _registration_rows(
        self,
        *,
        start: date,
        end: date,
        doctor_id: str | None,
        query: str | None,
    ) -> list[DoctorDeskPatientRead]:
        stmt = (
            select(PatientRegistration)
            .options(
                selectinload(PatientRegistration.patient),
                selectinload(PatientRegistration.doctor),
            )
            .where(
                PatientRegistration.is_active.is_(True),
                PatientRegistration.registration_date >= start,
                PatientRegistration.registration_date <= end,
            )
        )
        if doctor_id:
            stmt = stmt.where(PatientRegistration.doctor_id == doctor_id)
        if query and query.strip():
            like = f"%{query.strip()}%"
            stmt = stmt.join(Patient, PatientRegistration.patient_id == Patient.id).where(_name_filter(query))
        result = await self.session.execute(stmt)
        rows: list[DoctorDeskPatientRead] = []
        for reg in result.scalars().unique().all():
            patient = reg.patient
            rows.append(
                DoctorDeskPatientRead(
                    row_id=reg.id,
                    visit_date=reg.registration_date,
                    reference_no=reg.registration_no,
                    bill_no=None,
                    source="Registration",
                    patient_id=reg.patient_id,
                    patient_no=patient.patient_no if patient else None,
                    patient_name=_patient_name(patient),
                    age=patient.age if patient else None,
                    gender=patient.gender if patient else None,
                    doctor_id=reg.doctor_id,
                    doctor_name=reg.doctor.full_name if reg.doctor else None,
                    opd_bill_id=None,
                    single_service_bill_id=None,
                    created_at=reg.created_at,
                )
            )
        return rows

    async def _record_counts(self, patient_ids: list[str]) -> dict[str, int]:
        unique_ids = list({patient_id for patient_id in patient_ids if patient_id})
        if not unique_ids:
            return {}
        result = await self.session.execute(
            select(PatientDocument.patient_id, func.count())
            .where(
                PatientDocument.patient_id.in_(unique_ids),
                PatientDocument.is_active.is_(True),
            )
            .group_by(PatientDocument.patient_id)
        )
        return {patient_id: int(count) for patient_id, count in result.all()}


def _date_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = date.today()
    if date_from and date_to:
        start, end = date_from, date_to
    elif date_from:
        start = end = date_from
    elif date_to:
        start = end = date_to
    else:
        start = end = today
    if start > end:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="From date is after to date",
        )
    return start, end


def _name_filter(query: str):
    like = f"%{query.strip()}%"
    return or_(
        Patient.patient_no.ilike(like),
        Patient.first_name.ilike(like),
        Patient.middle_name.ilike(like),
        Patient.last_name.ilike(like),
        func.concat_ws(" ", Patient.first_name, Patient.middle_name, Patient.last_name).ilike(like),
    )
