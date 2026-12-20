"""Single Service OPD bills must keep the services ticked on the bill screen."""

import asyncio
import sys
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from modules.hospital.hms.schemas.single_service_opd import (
    SingleServiceOpdBillCreate,
    SingleServiceOpdBillUpdate,
)
from modules.hospital.hms.services.single_service_opd import SingleServiceOpdService


def _service():
    return SingleServiceOpdService.__new__(SingleServiceOpdService)


def _master(service_id: str, name: str):
    return SimpleNamespace(id=service_id, name=name, is_active=True)


def _option(*, show_sub=False, services=None, sub_services=None):
    service_rows = services or [
        SimpleNamespace(service_id="svc-dressing", service=_master("svc-dressing", "Dressing Charge")),
        SimpleNamespace(service_id="svc-pv", service=_master("svc-pv", "P V CHARGES")),
    ]
    return SimpleNamespace(
        show_sub_services=show_sub,
        services=service_rows,
        service_id=service_rows[0].service_id,
        service=service_rows[0].service,
        sub_services=sub_services or [],
    )


def test_plain_option_keeps_the_ticked_service():
    option = _option()
    service = _service()
    lines = [SimpleNamespace(service_id="svc-dressing", sub_service_id=None, rate=Decimal("500"))]

    entries, rates = asyncio.run(
        service._bill_services_and_rates(
            option,
            lines=lines,
            service_ids=["svc-dressing"],
            service_id="svc-dressing",
            total=Decimal("500"),
        )
    )

    assert [row[0].id for row in entries] == ["svc-dressing"]
    assert rates == [Decimal("500")]


def test_sub_service_option_without_subs_keeps_the_ticked_service():
    option = _option(show_sub=True)
    service = _service()
    lines = [SimpleNamespace(service_id="svc-dressing", sub_service_id=None, rate=Decimal("500"))]

    entries, rates = asyncio.run(
        service._bill_services_and_rates(
            option,
            lines=lines,
            service_ids=["svc-dressing"],
            service_id="svc-dressing",
            total=Decimal("500"),
        )
    )

    assert [row[0].id for row in entries] == ["svc-dressing"]
    assert rates == [Decimal("500")]


def test_sub_service_option_accepts_a_ticked_parent_service():
    parent = _master("svc-inj", "INJ")
    sub = SimpleNamespace(
        id="sub-inj-one",
        name="inj one",
        is_active=True,
        service_id="svc-inj",
        service=parent,
    )
    option = _option(
        show_sub=True,
        services=[
            SimpleNamespace(service_id="svc-dressing", service=_master("svc-dressing", "Dressing Charge")),
            SimpleNamespace(service_id="svc-inj", service=parent),
        ],
        sub_services=[SimpleNamespace(sub_service_id="sub-inj-one", sub_service=sub)],
    )
    service = _service()
    lines = [SimpleNamespace(service_id="svc-dressing", sub_service_id=None, rate=Decimal("500"))]

    entries, rates = asyncio.run(
        service._bill_services_and_rates(
            option,
            lines=lines,
            service_ids=["svc-dressing"],
            service_id="svc-dressing",
            total=Decimal("500"),
        )
    )

    assert [(row[0].id, row[1].id if row[1] else None) for row in entries] == [("svc-dressing", None)]
    assert rates == [Decimal("500")]


def test_sub_service_option_keeps_a_ticked_sub_service():
    parent = _master("svc-inj", "INJ")
    sub = SimpleNamespace(
        id="sub-inj-one",
        name="inj one",
        is_active=True,
        service_id="svc-inj",
        service=parent,
    )
    option = _option(
        show_sub=True,
        services=[SimpleNamespace(service_id="svc-inj", service=parent)],
        sub_services=[SimpleNamespace(sub_service_id="sub-inj-one", sub_service=sub)],
    )
    service = _service()
    lines = [
        SimpleNamespace(service_id="svc-inj", sub_service_id="sub-inj-one", rate=Decimal("150"))
    ]

    entries, rates = asyncio.run(
        service._bill_services_and_rates(
            option,
            lines=lines,
            service_ids=["svc-inj"],
            service_id="svc-inj",
            total=Decimal("150"),
        )
    )

    assert [(row[0].id, row[1].id if row[1] else None) for row in entries] == [
        ("svc-inj", "sub-inj-one")
    ]
    assert rates == [Decimal("150")]


def test_plain_option_requires_a_ticked_service():
    option = _option()
    service = _service()

    try:
        asyncio.run(
            service._bill_services_and_rates(
                option,
                lines=[],
                service_ids=[],
                service_id=None,
                total=Decimal("0"),
            )
        )
    except HTTPException as exc:
        assert exc.detail == "Select at least one service"
    else:
        raise AssertionError("expected a missing-service error")


def test_create_schema_keeps_parent_and_sub_service_lines():
    data = SingleServiceOpdBillCreate(
        option_id="opt-1",
        bill_date="2026-12-20",
        patient_name="VVVV",
        lines=[
            {"service_id": "svc-inj", "rate": "100"},
            {"service_id": "svc-inj", "sub_service_id": "sub-inj-one", "rate": "50"},
        ],
    )

    assert [ (line.service_id, line.sub_service_id) for line in data.lines ] == [
        ("svc-inj", None),
        ("svc-inj", "sub-inj-one"),
    ]
    assert data.rate == Decimal("150")


def test_update_schema_keeps_parent_and_sub_service_lines():
    data = SingleServiceOpdBillUpdate(
        lines=[
            {"service_id": "svc-inj", "rate": "100"},
            {"service_id": "svc-inj", "sub_service_id": "sub-inj-one", "rate": "50"},
        ],
    )

    assert [ (line.service_id, line.sub_service_id) for line in data.lines ] == [
        ("svc-inj", None),
        ("svc-inj", "sub-inj-one"),
    ]
    assert data.rate == Decimal("150")
