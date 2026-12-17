import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.api.deps import get_current_user, get_session
from erp_core.models.auth import UserType
from erp_core.schemas.user_mgmt import MessageResponse, UserTypeIn, UserTypeOut

router = APIRouter()


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "").strip().lower()).strip("_")
    return slug or "user_type"


async def _unique_code(session: AsyncSession, code: str, *, exclude_id: str | None = None) -> str:
    candidate = code
    suffix = 2
    while True:
        stmt = select(UserType).where(UserType.code == candidate)
        if exclude_id:
            stmt = stmt.where(UserType.id != exclude_id)
        if (await session.execute(stmt)).scalar_one_or_none() is None:
            return candidate
        candidate = f"{code}_{suffix}"
        suffix += 1


@router.get("", response_model=list[UserTypeOut])
async def list_user_types(_u=Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(UserType).order_by(UserType.sort_order, UserType.name))
    return list(result.scalars().all())


@router.post("", response_model=UserTypeOut)
async def create_user_type(
    data: UserTypeIn, _u=Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    if not data.name.strip():
        raise HTTPException(status_code=400, detail="Name is required")
    code = (data.code or "").strip().lower() or _slug(data.name)
    code = await _unique_code(session, code)
    obj = UserType(
        code=code,
        name=data.name.strip(),
        sort_order=data.sort_order,
        maps_to_doctor=data.maps_to_doctor,
        is_active=data.is_active,
    )
    session.add(obj)
    await session.flush()
    await session.refresh(obj)
    return obj


@router.patch("/{type_id}", response_model=UserTypeOut)
async def update_user_type(
    type_id: str,
    data: UserTypeIn,
    _u=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    obj = (await session.execute(select(UserType).where(UserType.id == type_id))).scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")
    if not data.name.strip():
        raise HTTPException(status_code=400, detail="Name is required")
    code = (data.code or "").strip().lower() or obj.code
    taken = (
        await session.execute(select(UserType).where(UserType.code == code, UserType.id != type_id))
    ).scalar_one_or_none()
    if taken:
        raise HTTPException(status_code=400, detail="User type code already exists")
    obj.code = code
    obj.name = data.name.strip()
    obj.sort_order = data.sort_order
    obj.maps_to_doctor = data.maps_to_doctor
    obj.is_active = data.is_active
    await session.flush()
    await session.refresh(obj)
    return obj


@router.delete("/{type_id}", response_model=MessageResponse)
async def deactivate_user_type(
    type_id: str,
    _u=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    obj = (await session.execute(select(UserType).where(UserType.id == type_id))).scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")
    obj.is_active = False
    await session.flush()
    return MessageResponse(message="User type deactivated")
