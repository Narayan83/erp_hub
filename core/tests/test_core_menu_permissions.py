import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from erp_core.services.menu import MenuService  # noqa: E402


class _MenuResult:
    def __init__(self, menus):
        self.menus = menus

    def scalars(self):
        return self

    def all(self):
        return self.menus


class _UserResult:
    def __init__(self, user):
        self.user = user

    def scalar_one_or_none(self):
        return self.user


class _Session:
    def __init__(self, user, menus):
        self.user = user
        self.menus = menus
        self.query_index = 0

    async def execute(self, _query):
        self.query_index += 1
        if self.query_index == 1:
            return _UserResult(self.user)
        if self.query_index == 2:
            return _MenuResult(self.menus)
        return _MenuResult([SimpleNamespace(menu_id="child", can_view=True)])


def test_child_permission_keeps_unassigned_parent_in_user_menu_tree():
    parent = SimpleNamespace(
        id="parent",
        parent_id=None,
        sort_order=1,
        code="clinical",
        label="Clinical",
    )
    child = SimpleNamespace(
        id="child",
        parent_id="parent",
        sort_order=1,
        code="doctor_desk",
        label="Doctor Desk",
    )
    user = SimpleNamespace(
        role_mappings=[
            SimpleNamespace(
                role=SimpleNamespace(is_active=True, role_name="Doctor"),
                role_id="doctor-role",
            )
        ]
    )
    service = MenuService(_Session(user, [parent, child]))

    tree = asyncio.run(service.get_user_menu_tree("doctor3"))

    assert tree == [
        {
            "code": "clinical",
            "label": "Clinical",
            "children": [{"code": "doctor_desk", "label": "Doctor Desk", "children": []}],
        }
    ]
