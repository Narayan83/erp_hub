"""Core role management, shared by every product.

Contract mirrors the Hospital module (GET/POST/PATCH + GET/PUT
/{role_id}/permissions with replace-all semantics) so the shared frontend
pages work against /roles and /hospital/roles alike. Products that mount
their own roles router first (GenERP) keep that implementation.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.api.deps import get_current_user, get_session
from erp_core.models.auth import Menu, Role, RoleMenuPermission, User
from erp_core.schemas.user_mgmt import (
    MessageResponse,
    RoleIn,
    RoleMenuPermissionOut,
    RoleOut,
    RolePermissionsUpdate,
    RoleUpdate,
)
from erp_core.services.menu import SUPER_ADMIN_ROLE

router = APIRouter()


async def _get_role(session: AsyncSession, role_id: str) -> Role:
    role = (
        await session.execute(select(Role).where(Role.id == role_id))
    ).scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    return role


def _guard_super_admin(role: Role, *, new_name: str | None = None, deactivating: bool = False) -> None:
    if role.role_name != SUPER_ADMIN_ROLE:
        return
    if deactivating:
        raise HTTPException(status_code=400, detail="Cannot deactivate the Super Admin role")
    if new_name is not None and new_name.strip() != SUPER_ADMIN_ROLE:
        raise HTTPException(status_code=400, detail="Cannot rename the Super Admin role")


@router.get("", response_model=list[RoleOut])
async def list_roles(_u: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Role).order_by(Role.role_name))
    return list(result.scalars().all())


@router.post("", response_model=RoleOut)
async def create_role(
    data: RoleIn, _u: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    name = data.role_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Role name is required")
    taken = (
        await session.execute(select(Role).where(Role.role_name == name))
    ).scalar_one_or_none()
    if taken:
        raise HTTPException(status_code=400, detail="Role name already exists")
    obj = Role(role_name=name, description=data.description, is_active=data.is_active)
    session.add(obj)
    await session.flush()
    await session.refresh(obj)
    return obj


@router.patch("/{role_id}", response_model=RoleOut)
async def update_role(
    role_id: str,
    data: RoleUpdate,
    _u: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    role = await _get_role(session, role_id)
    payload = data.model_dump(exclude_unset=True)
    _guard_super_admin(
        role,
        new_name=payload.get("role_name"),
        deactivating=payload.get("is_active") is False,
    )
    if payload.get("role_name"):
        name = payload["role_name"].strip()
        taken = (
            await session.execute(
                select(Role).where(Role.role_name == name, Role.id != role_id)
            )
        ).scalar_one_or_none()
        if taken:
            raise HTTPException(status_code=400, detail="Role name already exists")
        payload["role_name"] = name
    for field, value in payload.items():
        setattr(role, field, value)
    await session.flush()
    await session.refresh(role)
    return role


@router.delete("/{role_id}", response_model=MessageResponse)
async def deactivate_role(
    role_id: str,
    _u: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    role = await _get_role(session, role_id)
    _guard_super_admin(role, deactivating=True)
    role.is_active = False
    await session.flush()
    return MessageResponse(message="Role deactivated")


@router.get("/{role_id}/permissions", response_model=list[RoleMenuPermissionOut])
async def get_role_permissions(
    role_id: str,
    _u: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await _get_role(session, role_id)
    result = await session.execute(
        select(RoleMenuPermission).where(RoleMenuPermission.role_id == role_id)
    )
    return [
        RoleMenuPermissionOut(
            menu_id=p.menu_id,
            can_view=p.can_view,
            can_create=p.can_create,
            can_update=p.can_update,
            can_delete=p.can_delete,
        )
        for p in result.scalars().all()
    ]


@router.put("/{role_id}/permissions", response_model=MessageResponse)
async def set_role_permissions(
    role_id: str,
    data: RolePermissionsUpdate,
    _u: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await _get_role(session, role_id)
    menu_ids = list(dict.fromkeys(item.menu_id for item in data.permissions))
    if menu_ids:
        found = {
            m.id
            for m in (
                await session.execute(select(Menu).where(Menu.id.in_(menu_ids)))
            ).scalars().all()
        }
        if found != set(menu_ids):
            raise HTTPException(status_code=400, detail="Invalid menu in permissions")
    existing = (
        await session.execute(
            select(RoleMenuPermission).where(RoleMenuPermission.role_id == role_id)
        )
    ).scalars().all()
    for row in existing:
        await session.delete(row)
    await session.flush()
    for item in data.permissions:
        session.add(
            RoleMenuPermission(
                role_id=role_id,
                menu_id=item.menu_id,
                can_view=item.can_view,
                can_create=item.can_create,
                can_update=item.can_update,
                can_delete=item.can_delete,
            )
        )
    await session.flush()
    return MessageResponse(message="Permissions saved")
