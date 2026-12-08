from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.api.deps import get_current_user, get_session
from erp_core.models.auth import User
from erp_core.schemas.menu_management import (
    MenuManagementCreate,
    MenuManagementRead,
    MenuManagementUpdate,
)
from erp_core.services.menu_management import MenuManagementService

router = APIRouter()


@router.get("", response_model=list[MenuManagementRead])
async def list_menus(
    include_inactive: bool = Query(False),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await MenuManagementService(session).list_menus(include_inactive=include_inactive)


@router.get("/{menu_id}", response_model=MenuManagementRead)
async def get_menu(
    menu_id: str,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await MenuManagementService(session).get_menu(menu_id)


@router.post("", response_model=MenuManagementRead, status_code=201)
async def create_menu(
    data: MenuManagementCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await MenuManagementService(session).create_menu(data)


@router.patch("/{menu_id}", response_model=MenuManagementRead)
async def update_menu(
    menu_id: str,
    data: MenuManagementUpdate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await MenuManagementService(session).update_menu(menu_id, data)


@router.delete("/{menu_id}", response_model=MenuManagementRead)
async def delete_menu(
    menu_id: str,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await MenuManagementService(session).delete_menu(menu_id)
