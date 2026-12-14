from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.api.deps import get_current_user, get_session
from modules.hospital.hms.models.user import User
from modules.hospital.hms.schemas.patient_document import PatientDocumentCreate, PatientDocumentRead, PatientDocumentViewRead
from modules.hospital.hms.schemas.scanner import ScannerDeviceRead, ScannerScanRequest
from modules.hospital.hms.services.doctor_scope import is_doctor_login, linked_doctor_id
from modules.hospital.hms.services.patient_document import PatientDocumentService
from modules.hospital.hms.services.patient_document_files import (
    patient_document_media_type,
    resolve_patient_document_file,
)
from modules.hospital.hms.services.scanner import (
    ScannerError,
    ScannerNotFound,
    ScannerUnavailable,
    list_scanners,
    scan_image,
)

router = APIRouter()


def _optional_id(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


@router.get("", response_model=list[PatientDocumentRead])
async def list_patient_documents(
    patient_id: str = Query(...),
    doctor_id: str | None = Query(None),
    source: str | None = Query(None, pattern="^(SCAN|PAD)$"),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    # Doctor logins are scoped to their own doctor_id; the query value is ignored.
    linked = linked_doctor_id(current_user)
    effective_doctor = linked if is_doctor_login(current_user) else doctor_id
    return await PatientDocumentService(session).list_documents(
        patient_id=patient_id,
        doctor_id=effective_doctor,
        source=source,
        date_from=date_from,
        date_to=date_to,
    )


@router.post("", response_model=PatientDocumentRead, status_code=201)
async def upload_patient_document(
    patient_id: str = Form(...),
    file: UploadFile = File(...),
    document_date: str | None = Form(None),
    scanner_name: str | None = Form(None),
    remarks: str | None = Form(None),
    page_count: int = Form(1),
    original_name: str | None = Form(None),
    source: str | None = Form(None),
    doctor_id: str | None = Form(None),
    opd_bill_id: str | None = Form(None),
    single_service_bill_id: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    from datetime import date as date_type

    parsed_date = None
    if document_date:
        parsed_date = date_type.fromisoformat(document_date)

    data = PatientDocumentCreate(
        patient_id=patient_id,
        document_date=parsed_date,
        scanner_name=scanner_name,
        remarks=remarks,
        page_count=page_count,
        original_name=original_name,
        source=(source or "SCAN").strip().upper() or "SCAN",
        doctor_id=_optional_id(doctor_id),
        opd_bill_id=_optional_id(opd_bill_id),
        single_service_bill_id=_optional_id(single_service_bill_id),
    )
    return await PatientDocumentService(session).upload_document(
        data=data,
        upload=file,
        user=current_user,
    )


@router.get("/scanners", response_model=list[ScannerDeviceRead])
def get_scanners(current_user: User = Depends(get_current_user)):
    try:
        return [
            {"device_id": device.device_id, "name": device.name}
            for device in list_scanners()
        ]
    except ScannerUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ScannerError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/scan")
def capture_scanner_image(
    data: ScannerScanRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        scanned = scan_image(data.scanner_id)
    except ScannerNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ScannerUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ScannerError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    return Response(
        content=scanned.content,
        media_type=scanned.media_type,
        headers={
            "X-Scanned-File-Name": scanned.filename,
            "X-Scanned-Page-Count": str(scanned.page_count),
            "Cache-Control": "no-store",
        },
    )


@router.get("/{document_id}", response_model=PatientDocumentRead)
async def get_patient_document(
    document_id: str,
    doctor_id: str | None = Query(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    linked = linked_doctor_id(current_user)
    effective_doctor = linked if is_doctor_login(current_user) else doctor_id
    return await PatientDocumentService(session).get_document(
        document_id,
        doctor_id=effective_doctor,
    )


@router.get("/{document_id}/file")
async def download_patient_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    doc = await PatientDocumentService(session).get_document(document_id)
    file_path = resolve_patient_document_file(doc.file_path)
    if not file_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File not found on disk ({doc.original_name or doc.file_path})",
        )
    media_type, filename = patient_document_media_type(doc.file_path, doc.original_name)
    return FileResponse(file_path, media_type=media_type, filename=filename)


@router.post("/{document_id}/view", response_model=PatientDocumentViewRead)
async def mark_patient_document_viewed(
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if not current_user.doctor_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only doctor users can mark documents as viewed",
        )
    return await PatientDocumentService(session).mark_viewed(
        document_id,
        doctor_id=current_user.doctor_id,
    )
