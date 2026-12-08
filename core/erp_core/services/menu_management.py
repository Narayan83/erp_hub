import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.models.auth import Menu, Role, RoleMenuPermission
from erp_core.product_config import enabled_modules, get_product_name
from erp_core.schemas.menu_management import (
    MenuManagementCreate,
    MenuManagementRead,
    MenuManagementUpdate,
)

SUPER_ADMIN_ROLE = "Super Admin"
PROTECTED_MENU_CODES = frozenset({"dashboard", "menu_creation", "masters", "user_management"})


class MenuManagementService:
    def __init__(self, session: AsyncSession):
        self.session = session

    def _product_filter(self):
        return Menu.module.in_(enabled_modules())

    async def list_menus(self, *, include_inactive: bool = False) -> list[MenuManagementRead]:
        query = select(Menu).where(self._product_filter()).order_by(Menu.sort_order, Menu.label)
        if not include_inactive:
            query = query.where(Menu.is_active.is_(True))
        result = await self.session.execute(query)
        return [MenuManagementRead.model_validate(menu) for menu in result.scalars().all()]

    async def _get_menu(self, menu_id: str) -> Menu | None:
        result = await self.session.execute(
            select(Menu).where(Menu.id == menu_id, self._product_filter())
        )
        return result.scalar_one_or_none()

    async def get_menu(self, menu_id: str) -> MenuManagementRead:
        menu = await self._get_menu(menu_id)
        if not menu:
            raise HTTPException(status_code=404, detail="Menu not found")
        return MenuManagementRead.model_validate(menu)

    async def _get_by_code(self, code: str) -> Menu | None:
        result = await self.session.execute(select(Menu).where(Menu.code == code))
        return result.scalar_one_or_none()

    async def _next_auto_code(self, label: str) -> str:
        base = (label or "").strip().lower().replace(" ", "_").replace("-", "_")
        base = re.sub(r"[^a-z0-9_]", "", base)
        base = re.sub(r"_+", "_", base).strip("_")[:70]
        if not base or not base[0].isalpha():
            base = f"menu_{base}" if base else "menu"
        candidate = base
        suffix = 2
        while await self._get_by_code(candidate):
            tail = f"_{suffix}"
            candidate = f"{base[: 80 - len(tail)]}{tail}"
            suffix += 1
        return candidate

    async def _validate_parent(self, parent_id: str | None) -> Menu | None:
        if not parent_id:
            return None
        parent = await self._get_menu(parent_id)
        if not parent or not parent.is_active:
            raise HTTPException(status_code=400, detail="Parent menu not found")
        return parent

    async def create_menu(self, data: MenuManagementCreate) -> MenuManagementRead:
        await self._validate_parent(data.parent_id)
        label = data.label.strip()
        code = (data.code or "").strip() or await self._next_auto_code(label)
        existing = await self._get_by_code(code)
        if existing:
            if existing.is_active:
                raise HTTPException(status_code=400, detail="Menu code already exists")
            existing.label = label
            existing.parent_id = data.parent_id
            existing.icon = data.icon
            existing.sort_order = data.sort_order
            existing.legacy_mcode = data.legacy_mcode
            existing.legacy_form = data.legacy_form or existing.legacy_form or "MENUCRT"
            existing.parameters = data.parameters
            existing.is_active = True
            if existing.module != "core":
                existing.module = get_product_name()
            menu = existing
        else:
            menu = Menu(
                code=code,
                label=label,
                parent_id=data.parent_id,
                icon=data.icon,
                sort_order=data.sort_order,
                legacy_mcode=data.legacy_mcode,
                legacy_form=data.legacy_form or "MENUCRT",
                parameters=data.parameters,
                module=get_product_name(),
                is_active=data.is_active,
            )
            self.session.add(menu)

        await self.session.flush()
        await self._ensure_super_admin_permission(menu.id)
        await self.session.refresh(menu)
        return MenuManagementRead.model_validate(menu)

    async def update_menu(
        self, menu_id: str, data: MenuManagementUpdate
    ) -> MenuManagementRead:
        menu = await self._get_menu(menu_id)
        if not menu or not menu.is_active:
            raise HTTPException(status_code=404, detail="Menu not found")

        payload = data.model_dump(exclude_unset=True)
        if "parent_id" in payload:
            parent_id = payload["parent_id"]
            if parent_id == menu.id:
                raise HTTPException(status_code=400, detail="Menu cannot be its own parent")
            await self._validate_parent(parent_id)
            if parent_id and await self._is_descendant(menu.id, parent_id):
                raise HTTPException(
                    status_code=400,
                    detail="Cannot move a menu under one of its descendants",
                )

        for field, value in payload.items():
            if field == "label" and value is not None:
                value = value.strip()
            setattr(menu, field, value)
        await self.session.flush()
        await self.session.refresh(menu)
        return MenuManagementRead.model_validate(menu)

    async def delete_menu(self, menu_id: str) -> MenuManagementRead:
        menu = await self._get_menu(menu_id)
        if not menu or not menu.is_active:
            raise HTTPException(status_code=404, detail="Menu not found")
        if menu.code in PROTECTED_MENU_CODES:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot delete protected menu '{menu.code}'",
            )
        children = (
            await self.session.execute(
                select(Menu).where(
                    Menu.parent_id == menu.id,
                    Menu.is_active.is_(True),
                    self._product_filter(),
                )
            )
        ).scalars().all()
        if children:
            raise HTTPException(
                status_code=400,
                detail="Deactivate or reassign child menus first",
            )
        menu.is_active = False
        await self.session.flush()
        await self.session.refresh(menu)
        return MenuManagementRead.model_validate(menu)

    async def _is_descendant(self, ancestor_id: str, candidate_id: str) -> bool:
        result = await self.session.execute(
            select(Menu).where(Menu.is_active.is_(True), self._product_filter())
        )
        children_map: dict[str, list[str]] = {}
        for menu in result.scalars().all():
            if menu.parent_id:
                children_map.setdefault(menu.parent_id, []).append(menu.id)
        stack = list(children_map.get(ancestor_id, []))
        while stack:
            current = stack.pop()
            if current == candidate_id:
                return True
            stack.extend(children_map.get(current, []))
        return False

    async def _ensure_super_admin_permission(self, menu_id: str) -> None:
        role = (
            await self.session.execute(
                select(Role).where(
                    Role.role_name == SUPER_ADMIN_ROLE,
                    Role.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if not role:
            return
        existing = (
            await self.session.execute(
                select(RoleMenuPermission).where(
                    RoleMenuPermission.role_id == role.id,
                    RoleMenuPermission.menu_id == menu_id,
                )
            )
        ).scalar_one_or_none()
        if existing:
            return
        self.session.add(
            RoleMenuPermission(
                role_id=role.id,
                menu_id=menu_id,
                can_view=True,
                can_create=True,
                can_update=True,
                can_delete=True,
            )
        )
        await self.session.flush()
