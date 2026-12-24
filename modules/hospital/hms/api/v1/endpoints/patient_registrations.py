from datetime import date

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.api.deps import get_current_user, get_session
from modules.hospital.hms.models.user import User
from modules.hospital.hms.schemas.patient_registration import (
    PatientRegistrationCreate,
    PatientRegistrationRead,
)
from modules.hospital.hms.services.patient_registration import PatientRegistrationService

router = APIRouter()


@router.get("", response_model=list[PatientRegistrationRead])
async def list_registrations(
    date_from: date = Query(...),
    date_to: date = Query(...),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await PatientRegistrationService(session).list_registrations(date_from, date_to)


@router.post("", response_model=PatientRegistrationRead, status_code=201)
async def create_registration(
    data: PatientRegistrationCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await PatientRegistrationService(session).create_registration(data)


@router.delete("/{registration_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_registration(
    registration_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await PatientRegistrationService(session).delete_registration(registration_id, user)
    return None
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.api.deps import get_current_user, get_session
from modules.hospital.hms.models.user import User
from modules.hospital.hms.schemas.patient_registration import (
    PatientRegistrationCreate,
    PatientRegistrationRead,
)
from modules.hospital.hms.services.patient_registration import PatientRegistrationService

router = APIRouter()


@router.get("", response_model=list[PatientRegistrationRead])
async def list_registrations(
    date_from: date = Query(...),
    date_to: date = Query(...),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await PatientRegistrationService(session).list_registrations(date_from, date_to)


@router.post("", response_model=PatientRegistrationRead, status_code=201)
async def create_registration(
    data: PatientRegistrationCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await PatientRegistrationService(session).create_registration(data)
