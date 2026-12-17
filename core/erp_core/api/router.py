from fastapi import APIRouter

from erp_core.api.endpoints import (
    accounts,
    auth,
    company,
    dashboard_shortcuts,
    menu_management,
    menus,
    notifications,
    parties,
    print_configs,
    roles,
    user_roles,
    user_types,
    users,
)

core_router = APIRouter()
core_router.include_router(auth.router, prefix="/auth", tags=["auth"])
core_router.include_router(company.router, prefix="/company-profile", tags=["company"])
core_router.include_router(print_configs.router, prefix="/print-configs", tags=["print"])
core_router.include_router(parties.router, prefix="/parties", tags=["parties"])
core_router.include_router(accounts.router, prefix="/accounts", tags=["accounts"])
# User management is core functionality: every product (including one added
# later via config/products/*.json + modules/<name>) gets these routes from
# this router alone. A product that mounts its own router first (GenERP)
# keeps that implementation for the paths it defines.
core_router.include_router(users.router, prefix="/users", tags=["users"])
core_router.include_router(user_types.router, prefix="/user-types", tags=["user-types"])
core_router.include_router(roles.router, prefix="/roles", tags=["roles"])
core_router.include_router(user_roles.router, prefix="/user-roles", tags=["user-roles"])
core_router.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
core_router.include_router(menus.router, prefix="/menus", tags=["menus"])
core_router.include_router(dashboard_shortcuts.router, prefix="/dashboard", tags=["shortcuts"])
core_router.include_router(menu_management.router, prefix="/menu-management", tags=["menus"])
