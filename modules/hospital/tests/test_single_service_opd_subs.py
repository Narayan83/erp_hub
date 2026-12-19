"""Automatic sub-service linking for Single Service OPD options."""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from modules.hospital.hms.schemas.single_service_opd import SingleServiceOpdOptionCreate
from modules.hospital.hms.services.single_service_opd import SingleServiceOpdService


class _Result:
    def __init__(self, items):
        self._items = items

    def scalars(self):
        return self

    def all(self):
        return self._items


class _Session:
    def __init__(self, catalog):
        self.catalog = catalog
        self.added = []
        self.expired = []

    async def execute(self, stmt):
        return _Result(self.catalog)

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        pass

    def expire(self, obj, attribute_names):
        self.expired.append(list(attribute_names))


class _Link:
    def __init__(self, sub_service_id):
        self.sub_service_id = sub_service_id


def _service():
    return SingleServiceOpdService.__new__(SingleServiceOpdService)


def _item(*, show=True, links=None, service_id="svc-1"):
    return SimpleNamespace(
        id="opt-1",
        show_sub_services=show,
        sub_services=links or [],
        service_id=service_id,
        services=[],
    )


def test_ensure_links_backfills_missing_sub_services():
    catalog = [SimpleNamespace(id="sub-1"), SimpleNamespace(id="sub-2")]
    session = _Session(catalog)
    service = _service()
    service.session = session
    item = _item()

    asyncio.run(service._ensure_sub_service_links(item))

    assert [master.sub_service_id for master in session.added] == ["sub-1", "sub-2"]
    assert session.expired == [["sub_services"]]


def test_ensure_links_keeps_existing_links():
    session = _Session([SimpleNamespace(id="sub-1")])
    service = _service()
    service.session = session
    item = _item(links=[_Link("sub-1")])

    asyncio.run(service._ensure_sub_service_links(item))

    assert session.added == []


def test_ensure_links_skips_when_disabled():
    session = _Session([SimpleNamespace(id="sub-1")])
    service = _service()
    service.session = session
    item = _item(show=False)

    asyncio.run(service._ensure_sub_service_links(item))

    assert session.added == []


class _OptionRepo:
    def __init__(self, item):
        self.item = item

    async def get_by_name(self, name):
        return None

    async def next_sort_order(self):
        return 1

    async def get_by_id(self, option_id):
        return self.item


def test_create_option_derives_sub_services_without_selection():
    service_master = SimpleNamespace(id="svc-1", name="Consultation")
    sub_master = SimpleNamespace(id="sub-1", service_id="svc-1")
    loaded = SimpleNamespace(id="opt-1")
    service = _service()
    session = _Session([])
    service.session = session
    service.option_repo = _OptionRepo(loaded)
    service._require_services = AsyncMock(return_value=[service_master])
    service._require_doctor = AsyncMock(return_value=SimpleNamespace(id="doc-1"))
    service._unique_prefix = AsyncMock(return_value="PREFIX")
    service._menu_code_for_create = AsyncMock(return_value="MENU1")
    service._replace_option_services = AsyncMock()
    service._sub_services_for_masters = AsyncMock(return_value=[sub_master])
    service._replace_option_sub_services = AsyncMock()
    service._require_sub_services = AsyncMock(
        side_effect=AssertionError("sub services should not be required")
    )
    service._sync_menu = AsyncMock()
    service._option_to_read = AsyncMock(return_value={})

    data = SingleServiceOpdOptionCreate(
        name="OPD Consultation",
        service_ids=["svc-1"],
        show_sub_services=True,
        doctor_id="doc-1",
        default_rate="100",
    )

    result = asyncio.run(service.create_option(data))

    assert result == {}
    created = session.added[0]
    assert created.show_sub_services is True
    service._replace_option_sub_services.assert_awaited_once()
    _, linked = service._replace_option_sub_services.await_args.args
    assert linked == [sub_master]
    service._require_sub_services.assert_not_awaited()


def test_sub_services_for_masters_dedupes():
    catalog = [
        SimpleNamespace(id="sub-1"),
        SimpleNamespace(id="sub-1"),
        SimpleNamespace(id="sub-2"),
    ]
    session = _Session(catalog)
    service = _service()
    service.session = session
    masters = [SimpleNamespace(id="svc-1"), SimpleNamespace(id="svc-2")]

    result = asyncio.run(service._sub_services_for_masters(masters))

    assert [master.id for master in result] == ["sub-1", "sub-2"]