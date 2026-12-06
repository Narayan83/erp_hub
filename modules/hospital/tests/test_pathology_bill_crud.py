"""Pathology bill create, read, update, list, and cancel against the hospital database.

The bill rows are rolled back. Schema repair (patient party links) is committed
by application bootstrap, which is what lets the API start.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)


async def _bootstrap() -> None:
    from app.main import _bootstrap as start

    await start()


async def _run() -> None:
    await _bootstrap()

    from erp_core.database import get_session_factory
    from modules.hospital.hms.models.patient import Patient
    from modules.hospital.hms.models.pathology_parameter import (
        PathologyParameter,
        PathologyServiceParameter,
    )
    from modules.hospital.hms.models.patient_service_master import PatientServiceMaster
    from modules.hospital.hms.models.service_group import ServiceGroup
    from modules.hospital.hms.schemas.pathology_bill import (
        PathologyBillCreate,
        PathologyBillLineCreate,
        PathologyBillUpdate,
    )
    from modules.hospital.hms.services.pathology_bill import PathologyBillService
    from modules.hospital.hms.services.ipd_discharge import IpdDischargeService

    factory = get_session_factory()
    async with factory() as session:
        try:
            patient = (
                await session.execute(
                    select(Patient).where(Patient.is_active.is_(True)).limit(1)
                )
            ).scalar_one_or_none()
            assert patient is not None, "Need at least one active patient"

            group = (
                await session.execute(
                    select(ServiceGroup).where(ServiceGroup.code == "LAB")
                )
            ).scalar_one_or_none()
            if group is None:
                group = ServiceGroup(code="LAB", name="Lab", sort_order=3, is_active=True)
                session.add(group)
                await session.flush()

            service = PatientServiceMaster(
                code="PTESTCRUD",
                name="CRUD Test Haemoglobin",
                service_charge=Decimal("0"),
                rate=Decimal("150.00"),
                group_id=group.id,
                is_service_active=True,
                is_active=True,
            )
            session.add(service)
            await session.flush()

            svc = PathologyBillService(session)
            catalog = await svc.list_catalog(search="PTESTCRUD")
            assert any(item.code == "PTESTCRUD" for item in catalog), catalog
            ipd_catalog = await IpdDischargeService(session).list_catalog(search="PTESTCRUD")
            assert all(item.code != "PTESTCRUD" for item in ipd_catalog), ipd_catalog

            general_group = (
                await session.execute(
                    select(ServiceGroup).where(ServiceGroup.code == "GEN")
                )
            ).scalar_one_or_none()
            assert general_group is not None, "Need the general service group"
            misclassified_service = PatientServiceMaster(
                code="PTESTMAPPED",
                name="CRUD Test Pathology Mapping",
                service_charge=Decimal("0"),
                rate=Decimal("50.00"),
                group_id=general_group.id,
                is_service_active=True,
                is_active=True,
            )
            parameter = PathologyParameter(code="PTESTMAPPED", name="CRUD Test Parameter")
            session.add_all([misclassified_service, parameter])
            await session.flush()
            session.add(
                PathologyServiceParameter(
                    service_id=misclassified_service.id,
                    parameter_id=parameter.id,
                    sort_order=0,
                    is_required=True,
                    is_active=True,
                )
            )
            await session.flush()
            misclassified_catalog = await IpdDischargeService(session).list_catalog(
                search="PTESTMAPPED"
            )
            assert all(item.code != "PTESTMAPPED" for item in misclassified_catalog), misclassified_catalog

            expanded = await svc.expand_service("PTESTCRUD", patient_id=patient.id)
            assert len(expanded) == 1
            assert expanded[0].service_id == service.id
            assert expanded[0].rate == Decimal("150.00")

            created = await svc.create_bill(
                PathologyBillCreate(
                    patient_id=patient.id,
                    bill_date=date.today(),
                    sample_date=date.today(),
                    sample_no="SMP-CRUD",
                    remarks="crud create",
                    admin_charges=Decimal("10"),
                    scheme_discount=Decimal("5"),
                    lines=[
                        PathologyBillLineCreate(
                            service_id=service.id,
                            quantity=2,
                            rate=Decimal("150"),
                        )
                    ],
                )
            )
            assert created.bill_no
            assert created.status == "saved"
            assert created.patient_id == patient.id
            assert created.gross_amount == Decimal("300.00")
            assert created.net_amount == Decimal("305.00")
            assert created.order_status == "billed"
            assert created.sample_no == "SMP-CRUD"
            assert len(created.lines) == 1
            assert created.lines[0].service_code == "PTESTCRUD"
            assert created.lines[0].amount == Decimal("300.00")

            loaded = await svc.get_bill(created.id)
            assert loaded.bill_no == created.bill_no
            assert loaded.lines[0].quantity == 2

            by_no = await svc.get_bill_by_no(created.bill_no.lower())
            assert by_no.id == created.id

            listed = await svc.list_bills(search=created.bill_no)
            assert any(row.id == created.id for row in listed)

            by_patient = await svc.list_bills_by_patient(patient_id=patient.id)
            assert any(row.id == created.id for row in by_patient)
            assert any(row.sample_no == "SMP-CRUD" for row in by_patient)

            updated = await svc.update_bill(
                created.id,
                PathologyBillUpdate(
                    remarks="crud update",
                    admin_charges=Decimal("0"),
                    scheme_discount=Decimal("0"),
                    sample_no="SMP-EDIT",
                    lines=[
                        PathologyBillLineCreate(
                            service_id=service.id,
                            quantity=1,
                            rate=Decimal("80"),
                            result_value="11.2",
                        )
                    ],
                ),
            )
            assert updated.status == "modified"
            assert updated.remarks == "crud update"
            assert updated.net_amount == Decimal("80.00")
            assert updated.sample_no == "SMP-EDIT"
            assert len(updated.lines) == 1
            assert updated.lines[0].result_value == "11.2"
            assert updated.lines[0].quantity == 1

            cancelled = await svc.cancel_bill(created.id, reason="crud cancel")
            assert cancelled.status == "cancelled"
            assert cancelled.is_active is False
            assert "crud cancel" in (cancelled.remarks or "")

            try:
                await svc.get_bill(created.id)
            except HTTPException as exc:
                assert exc.status_code == 404
            else:
                raise AssertionError("Cancelled bill should not load")

            try:
                await svc.cancel_bill(created.id, reason="again")
            except HTTPException as exc:
                assert exc.status_code == 404
            else:
                raise AssertionError("Second cancel should not find an active bill")
        finally:
            await session.rollback()


def test_pathology_bill_crud() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    test_pathology_bill_crud()
    print("pathology bill CRUD ok")
