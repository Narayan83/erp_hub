"""Core user management is shared by every product, including future ones.

These tests pin the contracts that make that true without a database:
- core_router registers the full user-management surface,
- seed always includes the User Management menus (both menu modes),
- schemas distinguish "role_ids not sent" from "role_ids = []".
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

os.environ.setdefault("ERP_PRODUCT", "lodge")

from erp_core.api.endpoints.user_types import _slug  # noqa: E402
from erp_core.api.router import core_router  # noqa: E402
from erp_core.schemas.user_mgmt import UserCreate, UserOut, UserUpdate  # noqa: E402
from erp_core.services import seed as seed_mod  # noqa: E402

USER_CODES = {
    "user_management",
    "user_addition_modification",
    "user_type_creation",
    "role_management",
    "role_menu_permissions",
    "user_role_mapping",
    "notification_setup",
}


def _openapi_paths() -> dict:
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(core_router, prefix="/api/v1")
    return app.openapi()["paths"]


def test_core_router_registers_full_user_management_surface():
    paths = _openapi_paths()
    expected = {
        "/api/v1/users": {"get", "post"},
        "/api/v1/users/{user_id}": {"patch", "put", "delete"},
        "/api/v1/user-types": {"get", "post"},
        "/api/v1/user-types/{type_id}": {"patch", "delete"},
        "/api/v1/roles": {"get", "post"},
        "/api/v1/roles/{role_id}": {"patch", "delete"},
        "/api/v1/roles/{role_id}/permissions": {"get", "put"},
        "/api/v1/user-roles": {"get", "post"},
        "/api/v1/user-roles/{mapping_id}": {"delete"},
        "/api/v1/notifications/setup": {"get", "put"},
        "/api/v1/menus": {"get"},
        "/api/v1/auth/login": {"post"},
    }
    for path, methods in expected.items():
        assert path in paths, path
        assert methods <= set(paths[path]), (path, paths[path].keys())


def test_seed_complete_mode_without_module_menus_still_gets_user_management(monkeypatch):
    monkeypatch.setattr(seed_mod, "enabled_modules", lambda: ["core", "future_product"])
    monkeypatch.setattr(seed_mod, "load_module_menus", lambda name: [])
    wanted = seed_mod._wanted_menus({"name": "future_product", "menu_mode": "complete"}, {})

    assert USER_CODES <= set(wanted)
    for code in USER_CODES - {"user_management"}:
        assert wanted[code][1] == "user_management", code
        assert wanted[code][3] == "core", code


def test_seed_complete_mode_keeps_product_label_for_user_screens(monkeypatch):
    monkeypatch.setattr(seed_mod, "enabled_modules", lambda: ["core", "future_product"])
    monkeypatch.setattr(
        seed_mod,
        "load_module_menus",
        lambda name: [("user_addition_modification", "Team Members", "user_management", 1)],
    )
    wanted = seed_mod._wanted_menus({"name": "future_product", "menu_mode": "complete"}, {})

    assert wanted["user_addition_modification"][0] == "Team Members"
    assert wanted["user_management"][0] == "User Management"
    assert "role_management" in wanted


def test_seed_extend_mode_includes_user_management(monkeypatch):
    monkeypatch.setattr(seed_mod, "enabled_modules", lambda: ["core", "future_product"])
    monkeypatch.setattr(seed_mod, "load_module_menus", lambda name: [])
    wanted = seed_mod._wanted_menus({"name": "future_product"}, {})

    assert USER_CODES <= set(wanted)


def test_user_schemas_role_ids_semantics():
    create = UserCreate(password="secret123", full_name="Test User")
    assert create.role_ids is None

    update = UserUpdate(full_name="Renamed")
    assert "role_ids" not in update.model_dump(exclude_unset=True)

    cleared = UserUpdate(role_ids=[])
    assert cleared.model_dump(exclude_unset=True)["role_ids"] == []

    out = UserOut(id="1", email="a@b.c", full_name="A", is_active=True)
    assert out.role_ids == []
    assert out.roles == []


def test_user_type_slug_for_auto_code():
    assert _slug("Shift Incharge") == "shift_incharge"
    assert _slug("  Doctor / Nurse  ") == "doctor_nurse"
    assert _slug("") == "user_type"
