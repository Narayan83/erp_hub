from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.api.deps import get_current_user, get_session
from modules.hospital.hms.models.user import User
from modules.hospital.hms.schemas.district import DistrictCreate, DistrictRead, DistrictUpdate
from modules.hospital.hms.services.district import DistrictService

router = APIRouter()


@router.get("", response_model=list[DistrictRead])
async def list_districts(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await DistrictService(session).list_districts()


@router.post("", response_model=DistrictRead, status_code=201)
async def create_district(
    data: DistrictCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await DistrictService(session).create_district(data)


@router.patch("/{district_id}", response_model=DistrictRead)
async def update_district(
    district_id: str,
    data: DistrictUpdate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await DistrictService(session).update_district(district_id, data)


@router.delete("/{district_id}", response_model=DistrictRead)
async def delete_district(
    district_id: str,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await DistrictService(session).delete_district(district_id)
