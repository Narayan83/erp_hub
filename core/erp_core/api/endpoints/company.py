from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.api.deps import get_current_user, get_session
from erp_core.models.auth import User
from erp_core.models.masters import CompanyProfile
from erp_core.schemas.masters import CompanyProfileOut, CompanyProfileUpdate
from erp_core.services.org_name import resolve_settings_name, store_settings_name

router = APIRouter()


@router.get("", response_model=CompanyProfileOut)
async def get_company(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    row = (
        await session.execute(select(CompanyProfile).where(CompanyProfile.code == "MAIN"))
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Company profile not found")
    out = CompanyProfileOut.model_validate(row)
    out.name = await resolve_settings_name(session, row)
    return out


@router.put("", response_model=CompanyProfileOut)
async def update_company(
    data: CompanyProfileUpdate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    row = (
        await session.execute(select(CompanyProfile).where(CompanyProfile.code == "MAIN"))
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Company profile not found")
    updates = data.model_dump(exclude_unset=True)
    name = updates.pop("name", None)
    for key, value in updates.items():
        setattr(row, key, value)
    if name is not None and str(name).strip():
        store_settings_name(row, str(name))
    await session.flush()
    out = CompanyProfileOut.model_validate(row)
    out.name = await resolve_settings_name(session, row)
    return out
