from datetime import date, datetime, timezone

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.models.opd_bill import OpdBill
from modules.hospital.hms.models.patient_document import PatientDocument, PatientDocumentView
from modules.hospital.hms.models.single_service_opd import SingleServiceOpdBill
from modules.hospital.hms.models.user import User
from modules.hospital.hms.repositories.patient import PatientRepository
from modules.hospital.hms.repositories.patient_document import PatientDocumentRepository
from modules.hospital.hms.schemas.patient_document import PatientDocumentCreate, PatientDocumentRead, PatientDocumentViewRead
from modules.hospital.hms.services.doctor_desk import DoctorDeskService
from modules.hospital.hms.services.doctor_scope import is_doctor_login, linked_doctor_id
from modules.hospital.hms.services.patient_document_files import (
    save_patient_document_bytes,
    save_patient_document_pdf,
)


class PatientDocumentService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = PatientDocumentRepository(session)
        self.patient_repo = PatientRepository(session)

    def _patient_name(self, patient) -> str | None:
        if not patient:
            return None
        parts = [patient.first_name, patient.middle_name, patient.last_name]
        return " ".join(p for p in parts if p)

    def _to_read(
        self,
        doc: PatientDocument,
        *,
        doctor_id: str | None = None,
    ) -> PatientDocumentRead:
        viewed = None
        viewed_flag = False
        if doctor_id and doc.views:
            for view in doc.views:
                if view.doctor_id == doctor_id:
                    viewed_flag = True
                    viewed = view.viewed_at
                    break
        doctor_name = doc.doctor.full_name if doc.doctor_id and doc.doctor else None
        return PatientDocumentRead.model_validate(doc).model_copy(
            update={
                "patient_no": doc.patient.patient_no if doc.patient else None,
                "patient_name": self._patient_name(doc.patient),
                "scanned_by_name": doc.scanned_by.full_name if doc.scanned_by else None,
                "doctor_name": doctor_name,
                "viewed_by_current_doctor": viewed_flag,
                "viewed_at": viewed,
            }
        )

    async def list_documents(
        self,
        *,
        patient_id: str,
        doctor_id: str | None = None,
        source: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[PatientDocumentRead]:
        patient = await self.patient_repo.get_by_id(patient_id)
        if not patient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
        rows = await self.repo.list_by_patient(
            patient_id=patient_id,
            source=source,
            date_from=date_from,
            date_to=date_to,
        )
        return [self._to_read(row, doctor_id=doctor_id) for row in rows]

    async def upload_document(
        self,
        *,
        data: PatientDocumentCreate,
        upload: UploadFile,
        user: User,
    ) -> PatientDocumentRead:
        patient = await self.patient_repo.get_by_id(data.patient_id)
        if not patient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

        source = (data.source or "SCAN").strip().upper()
        if source not in {"SCAN", "PAD"}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source must be SCAN or PAD")

            doctor_for_page = data.doctor_id
            if source == "PAD":
                if is_doctor_login(user):
                    doctor_for_page = linked_doctor_id(user)
                elif not doctor_for_page:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Select a doctor before writing on the pad",
                    )
                on_desk = await DoctorDeskService(self.session).patient_on_desk(
                    doctor_id=doctor_for_page or "",
                    patient_id=data.patient_id,
                )
                if not on_desk:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You can add pad pages only for patients on the selected doctor's desk",
                    )
                content = await upload.read()
            if not content.startswith(b"\x89PNG"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Writing pad pages must be PNG images",
                )
            file_path, file_size = save_patient_document_bytes(data.patient_id, content, ".png")
        else:
            if is_doctor_login(user):
                doctor_for_page = linked_doctor_id(user)
            file_path, file_size = await save_patient_document_pdf(data.patient_id, upload)

        await self._check_bill_links(data, doctor_id=doctor_for_page if source == "PAD" else None)
        doc = PatientDocument(
            patient_id=data.patient_id,
            file_path=file_path,
            original_name=data.original_name or upload.filename,
            document_type="patient_document",
            page_count=data.page_count,
            file_size_bytes=file_size,
            scanner_name=data.scanner_name,
            scanned_by_user_id=user.id,
            entered_by_user_id=user.id,
            document_date=data.document_date or date.today(),
            remarks=data.remarks,
            is_active=True,
            source=source,
            doctor_id=doctor_for_page,
            opd_bill_id=data.opd_bill_id,
            single_service_bill_id=data.single_service_bill_id,
        )
        self.session.add(doc)
        await self.session.flush()
        loaded = await self.repo.get_with_relations(doc.id)
        return self._to_read(loaded)  # type: ignore[arg-type]

    async def get_document(self, document_id: str, *, doctor_id: str | None = None) -> PatientDocumentRead:
        doc = await self.repo.get_with_relations(document_id)
        if not doc or not doc.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        return self._to_read(doc, doctor_id=doctor_id)

    async def mark_viewed(self, document_id: str, *, doctor_id: str) -> PatientDocumentViewRead:
        doc = await self.repo.get_with_relations(document_id)
        if not doc or not doc.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

        existing = await self.repo.get_view(document_id=document_id, doctor_id=doctor_id)
        if existing:
            return PatientDocumentViewRead.model_validate(existing)

        view = PatientDocumentView(
            document_id=document_id,
            doctor_id=doctor_id,
            viewed_at=datetime.now(timezone.utc),
        )
        self.session.add(view)
        await self.session.flush()
        return PatientDocumentViewRead.model_validate(view)

    async def _check_bill_links(self, data: PatientDocumentCreate, *, doctor_id: str | None) -> None:
        if data.opd_bill_id:
            bill = await self.session.get(OpdBill, data.opd_bill_id)
            if not bill or not bill.is_active or bill.patient_id != data.patient_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="OPD bill does not match this patient",
                )
            if doctor_id and bill.doctor_id and bill.doctor_id != doctor_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="That OPD bill belongs to another doctor",
                )
        if data.single_service_bill_id:
            bill = await self.session.get(SingleServiceOpdBill, data.single_service_bill_id)
            if (
                not bill
                or not bill.is_active
                or (bill.patient_id and bill.patient_id != data.patient_id)
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Single service bill does not match this patient",
                )
            if doctor_id and bill.doctor_id and bill.doctor_id != doctor_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="That bill belongs to another doctor",
                )
