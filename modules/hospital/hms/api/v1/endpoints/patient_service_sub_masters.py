from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.api.deps import get_current_user, get_session
from modules.hospital.hms.models.user import User
from modules.hospital.hms.schemas.patient_service_sub_master import (
    PatientServiceSubMasterCreate,
    PatientServiceSubMasterRead,
    PatientServiceSubMasterUpdate,
)
from modules.hospital.hms.services.patient_service_sub_master import PatientServiceSubMasterService

router = APIRouter()


@router.get("", response_model=list[PatientServiceSubMasterRead])
async def list_patient_service_sub_services(
    service_id: str | None = Query(None),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await PatientServiceSubMasterService(session).list_sub_services(
        service_id=service_id
    )


@router.get("/{sub_id}", response_model=PatientServiceSubMasterRead)
async def get_patient_service_sub_service(
    sub_id: str,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await PatientServiceSubMasterService(session).get_sub_service(sub_id)


@router.post("", response_model=PatientServiceSubMasterRead, status_code=201)
async def create_patient_service_sub_service(
    data: PatientServiceSubMasterCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await PatientServiceSubMasterService(session).create_sub_service(data)


@router.patch("/{sub_id}", response_model=PatientServiceSubMasterRead)
async def update_patient_service_sub_service(
    sub_id: str,
    data: PatientServiceSubMasterUpdate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await PatientServiceSubMasterService(session).update_sub_service(sub_id, data)


@router.delete("/{sub_id}", response_model=PatientServiceSubMasterRead)
async def delete_patient_service_sub_service(
    sub_id: str,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await PatientServiceSubMasterService(session).delete_sub_service(sub_id)
