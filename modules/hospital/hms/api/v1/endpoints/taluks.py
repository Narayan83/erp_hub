from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.api.deps import get_current_user, get_session
from modules.hospital.hms.models.user import User
from modules.hospital.hms.schemas.taluk import TalukCreate, TalukRead, TalukUpdate
from modules.hospital.hms.services.taluk import TalukService

router = APIRouter()


@router.get("", response_model=list[TalukRead])
async def list_taluks(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await TalukService(session).list_taluks()


@router.post("", response_model=TalukRead, status_code=201)
async def create_taluk(
    data: TalukCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await TalukService(session).create_taluk(data)


@router.patch("/{taluk_id}", response_model=TalukRead)
async def update_taluk(
    taluk_id: str,
    data: TalukUpdate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await TalukService(session).update_taluk(taluk_id, data)


@router.delete("/{taluk_id}", response_model=TalukRead)
async def delete_taluk(
    taluk_id: str,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await TalukService(session).delete_taluk(taluk_id)
