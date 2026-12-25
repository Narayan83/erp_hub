from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from modules.hospital.hms.schemas.menu import MenuPermissions  # noqa: E402
from modules.hospital.hms.services.menu import MenuService  # noqa: E402


def _menu(menu_id: str, code: str, parent_id: str | None):
    return SimpleNamespace(
        id=menu_id,
        code=code,
        label=code.replace("_", " ").title(),
        parent_id=parent_id,
        icon=None,
        sort_order=1,
        legacy_mcode=None,
        legacy_form=None,
        parameters=None,
    )


def test_child_view_permission_includes_unassigned_parent_container():
    parent = _menu("main-menu", "clinical", None)
    child = _menu("doctor-menu", "doctor_desk", "main-menu")

    tree = MenuService(None)._build_tree(
        [parent, child],
        parent_id=None,
        permission_map={"doctor-menu": MenuPermissions(can_view=True)},
        is_super_admin=False,
    )

    assert len(tree) == 1
    assert tree[0].code == "clinical"
    assert tree[0].permissions.can_view is True
    assert [node.code for node in tree[0].children] == ["doctor_desk"]
