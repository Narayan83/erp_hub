"""Flat menu list for the shared Role Menu Permissions screen.

Full menu CRUD stays on /menu-management; this is the read-only list the
permissions matrix needs (same contract as Hospital's /hospital/menus).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.api.deps import get_current_user, get_session
from erp_core.models.auth import User
from erp_core.schemas.menu_management import MenuManagementRead
from erp_core.services.menu_management import MenuManagementService

router = APIRouter()


@router.get("", response_model=list[MenuManagementRead])
async def list_menus(
    _u: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    return await MenuManagementService(session).list_menus()
