import re
from datetime import date
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.product_config import get_product_name
from modules.hospital.hms.models.doctor import Doctor
from modules.hospital.hms.models.menu import Menu
from modules.hospital.hms.models.patient_service_master import PatientServiceMaster
from modules.hospital.hms.models.patient_service_sub_master import PatientServiceSubMaster
from modules.hospital.hms.models.payment_mode import PaymentMode
from modules.hospital.hms.models.role_menu_permission import RoleMenuPermission
from modules.hospital.hms.models.single_service_opd import (
    SingleServiceOpdBill,
    SingleServiceOpdBillLine,
    SingleServiceOpdOption,
    SingleServiceOpdOptionService,
    SingleServiceOpdOptionSubService,
)
from modules.hospital.hms.repositories.patient import PatientRepository
from modules.hospital.hms.repositories.single_service_opd import (
    SingleServiceOpdBillRepository,
    SingleServiceOpdOptionRepository,
)
from modules.hospital.hms.schemas.single_service_opd import (
    SingleServiceOpdBillCreate,
    SingleServiceOpdBillRead,
    SingleServiceOpdBillReportRead,
    SingleServiceOpdBillReportRow,
    SingleServiceOpdBillServiceRead,
    SingleServiceOpdBillUpdate,
    SingleServiceOpdOptionCreate,
    SingleServiceOpdOptionRead,
    SingleServiceOpdOptionServiceRead,
    SingleServiceOpdOptionSubServiceRead,
    SingleServiceOpdOptionUpdate,
    SingleServiceOpdUnlinkedMenuRead,
)
from modules.hospital.hms.services.bill_number import BillNumberService

MENU_CODE_PREFIX = "sso_"


def suggest_prefix(name: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", (name or "").upper())
    if not words:
        return "SSO"
    if len(words) == 1:
        return words[0][:6]
    return "".join(word[0] for word in words)[:6] or "SSO"


def suggest_menu_code(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "").strip().lower()).strip("_")
    slug = (slug[:40] or "bill")
    return f"{MENU_CODE_PREFIX}{slug}"


class SingleServiceOpdService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.option_repo = SingleServiceOpdOptionRepository(session)
        self.bill_repo = SingleServiceOpdBillRepository(session)
        self.patient_repo = PatientRepository(session)
        self.bill_no_svc = BillNumberService(session)

    @staticmethod
    def _service_rows(item: SingleServiceOpdOption) -> list[SingleServiceOpdOptionServiceRead]:
        rows: list[SingleServiceOpdOptionServiceRead] = []
        for link in item.services or []:
            master = link.service
            rows.append(
                SingleServiceOpdOptionServiceRead(
                    service_id=link.service_id,
                    service_code=master.code if master else None,
                    service_name=(master.name if master else "") or "",
                    rate=SingleServiceOpdService._catalog_rate(master),
                    service_charge=(
                        Decimal(str(master.service_charge))
                        if master and master.service_charge is not None
                        else None
                    ),
                    sort_order=int(link.sort_order or 0),
                )
            )
        if rows:
            return rows
        # Legacy rows before the junction table was populated.
        if item.service_id:
            master = item.service
            return [
                SingleServiceOpdOptionServiceRead(
                    service_id=item.service_id,
                    service_code=master.code if master else None,
                    service_name=item.service_name
                    or (master.name if master else "")
                    or "",
                    rate=SingleServiceOpdService._catalog_rate(master),
                    service_charge=(
                        Decimal(str(master.service_charge))
                        if master and master.service_charge is not None
                        else None
                    ),
                    sort_order=0,
                )
            ]
        return []

    @staticmethod
    def _sub_service_rows(
        item: SingleServiceOpdOption,
    ) -> list[SingleServiceOpdOptionSubServiceRead]:
        rows: list[SingleServiceOpdOptionSubServiceRead] = []
        for link in item.sub_services or []:
            master = link.sub_service
            rows.append(
                SingleServiceOpdOptionSubServiceRead(
                    sub_service_id=link.sub_service_id,
                    service_id=master.service_id if master else item.service_id,
                    sub_service_code=master.code if master else None,
                    sub_service_name=(master.name if master else "") or "",
                    rate=SingleServiceOpdService._catalog_sub_rate(master),
                    service_charge=(
                        Decimal(str(master.service_charge))
                        if master and master.service_charge is not None
                        else None
                    ),
                    sort_order=int(link.sort_order or 0),
                )
            )
        if rows:
            return rows
        return []

    @staticmethod
    def _catalog_sub_rate(master: PatientServiceSubMaster | None) -> Decimal | None:
        if master is None:
            return None
        rate = Decimal(str(master.rate or 0))
        charge = Decimal(str(master.service_charge or 0))
        if rate > 0:
            return rate
        if charge > 0:
            return charge
        return rate

    @staticmethod
    def _catalog_rate(master: PatientServiceMaster | None) -> Decimal | None:
        """Rate entered on the service. Service charge is used when rate was left at zero."""
        if master is None:
            return None
        rate = Decimal(str(master.rate or 0))
        charge = Decimal(str(master.service_charge or 0))
        if rate > 0:
            return rate
        if charge > 0:
            return charge
        return rate

    async def _option_to_read(self, item: SingleServiceOpdOption) -> SingleServiceOpdOptionRead:
        services = self._service_rows(item)
        sub_services = self._sub_service_rows(item)
        if item.show_sub_services and not sub_services:
            service_ids = [row.service_id for row in services] or [item.service_id]
            sub_masters = await self._sub_services_for_service_ids(service_ids)
            sub_services = [
                SingleServiceOpdOptionSubServiceRead(
                    sub_service_id=master.id,
                    service_id=master.service_id,
                    sub_service_code=master.code,
                    sub_service_name=master.name,
                    rate=SingleServiceOpdService._catalog_sub_rate(master),
                    service_charge=(
                        Decimal(str(master.service_charge))
                        if master.service_charge is not None
                        else None
                    ),
                    sort_order=0,
                )
                for master in sub_masters
            ]
        if services:
            service_id = services[0].service_id
            service_name = ", ".join(
                row.service_name for row in services if row.service_name
            ) or item.service_name
        else:
            service_id = item.service_id
            service_name = item.service_name or (item.service.name if item.service else "")
        return SingleServiceOpdOptionRead(
            id=item.id,
            name=item.name,
            menu_code=item.menu_code,
            service_id=service_id,
            service_name=service_name,
            services=services,
            sub_services=sub_services,
            doctor_id=item.doctor_id,
            doctor_name=item.doctor.full_name if item.doctor else None,
            use_patient_id=item.use_patient_id,
            services_start_unselected=bool(item.services_start_unselected),
            show_sub_services=bool(item.show_sub_services),
            default_rate=Decimal(str(item.default_rate or 0)),
            bill_prefix=item.bill_prefix,
            sort_order=item.sort_order,
            is_active=item.is_active,
        )

    @staticmethod
    def _bill_service_rows(bill: SingleServiceOpdBill) -> list[SingleServiceOpdBillServiceRead]:
        rows = [
            SingleServiceOpdBillServiceRead(
                service_id=line.service_id,
                service_name=line.service_name,
                rate=Decimal(str(line.rate or 0)),
                sort_order=int(line.sort_order or 0),
                sub_service_id=line.sub_service_id,
                sub_service_name=line.sub_service.name if line.sub_service else None,
            )
            for line in (bill.lines or [])
        ]
        if rows:
            return rows
        if bill.service_id or bill.service_name:
            return [
                SingleServiceOpdBillServiceRead(
                    service_id=bill.service_id or "",
                    service_name=bill.service_name or "",
                    rate=Decimal(str(bill.rate or 0)),
                    sort_order=0,
                )
            ]
        return []

    @classmethod
    def _bill_to_read(cls, bill: SingleServiceOpdBill) -> SingleServiceOpdBillRead:
        services = cls._bill_service_rows(bill)
        return SingleServiceOpdBillRead(
            id=bill.id,
            bill_no=bill.bill_no,
            bill_date=bill.bill_date,
            option_id=bill.option_id,
            option_name=bill.option.name if bill.option else None,
            patient_id=bill.patient_id,
            patient_no=bill.patient_no,
            patient_name=bill.patient_name,
            doctor_id=bill.doctor_id,
            doctor_name=bill.doctor.full_name if bill.doctor else None,
            service_id=services[0].service_id if services else bill.service_id,
            service_name=bill.service_name,
            services=services,
            rate=Decimal(str(bill.rate)),
            payment_mode_id=bill.payment_mode_id,
            payment_mode_name=bill.payment_mode_name or "Cash",
        )

    async def list_options(self) -> list[SingleServiceOpdOptionRead]:
        await self.ensure_option_menus()
        items = await self.option_repo.list_all()
        reads: list[SingleServiceOpdOptionRead] = []
        for item in items:
            reads.append(await self._option_to_read(item))
        return reads

    async def ensure_option_menus(self) -> None:
        """Create or repair the Billing submenu for every saved option.

        Options can exist without a menu row (older saves, or a startup seed that
        turned generated menus off). Each active option must be a child of Billing.
        """
        items = await self.option_repo.list_all()
        for item in items:
            await self._sync_menu(item, grant_permissions=True)

    async def list_unlinked_menus(self) -> list[SingleServiceOpdUnlinkedMenuRead]:
        """Billing menus left behind with no option row, so the bill screen cannot open."""
        linked = set(
            (
                await self.session.execute(select(SingleServiceOpdOption.menu_code))
            ).scalars().all()
        )
        result = await self.session.execute(
            select(Menu)
            .where(Menu.code.startswith(MENU_CODE_PREFIX), Menu.is_active.is_(True))
            .order_by(Menu.sort_order, Menu.label)
        )
        rows: list[SingleServiceOpdUnlinkedMenuRead] = []
        for menu in result.scalars().all():
            if menu.code in linked:
                continue
            rows.append(
                SingleServiceOpdUnlinkedMenuRead(
                    menu_code=menu.code,
                    name=menu.label,
                    sort_order=int(menu.sort_order or 0),
                )
            )
        return rows

    async def _ensure_sub_service_links(self, item: SingleServiceOpdOption) -> None:
        """Backfill missing sub-service links for options that predate automatic linking."""
        if not item.show_sub_services:
            return
        service_ids = [link.service_id for link in (item.services or [])]
        if not service_ids and item.service_id:
            service_ids = [item.service_id]
        if not service_ids:
            return
        catalog = await self._sub_services_for_service_ids(service_ids)
        linked_ids = {link.sub_service_id for link in (item.sub_services or [])}
        if all(master.id in linked_ids for master in catalog):
            return
        existing_masters = [
            link.sub_service for link in (item.sub_services or []) if link.sub_service
        ]
        merged = existing_masters + [master for master in catalog if master.id not in linked_ids]
        await self._replace_option_sub_services(item, merged)

    async def get_option_by_menu(self, menu_code: str) -> SingleServiceOpdOptionRead:
        item = await self.option_repo.get_by_menu_code(menu_code)
        if item:
            await self._ensure_sub_service_links(item)
            item = await self.option_repo.get_by_menu_code(menu_code)
            return await self._option_to_read(item)
        any_item = await self.option_repo.get_by_menu(menu_code)
        if any_item is not None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="This billing option is inactive. Turn Active on in Single Service OPD Setup.",
            )
        menu = (
            await self.session.execute(select(Menu).where(Menu.code == menu_code))
        ).scalar_one_or_none()
        if menu is not None and (menu.code or "").startswith(MENU_CODE_PREFIX):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    "This billing menu has no setup in this software. "
                    "Open Single Service OPD Setup, select it, and save to activate it."
                ),
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This billing option is not set up or is inactive.",
        )

    async def create_option(self, data: SingleServiceOpdOptionCreate) -> SingleServiceOpdOptionRead:
        name = data.name.strip()
        if await self.option_repo.get_by_name(name):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Option name already exists")
        masters = await self._require_services(data.service_ids or [])
        primary = masters[0]
        doctor = await self._require_doctor(data.doctor_id)
        prefix = await self._unique_prefix(data.bill_prefix or suggest_prefix(name))
        menu_code = await self._menu_code_for_create(name, data.menu_code)
        item = SingleServiceOpdOption(
            name=name,
            menu_code=menu_code,
            service_id=primary.id,
            service_name=primary.name,
            doctor_id=doctor.id,
            use_patient_id=data.use_patient_id,
            services_start_unselected=data.services_start_unselected,
            default_rate=float(data.default_rate),
            bill_prefix=prefix,
            sort_order=await self.option_repo.next_sort_order(),
            is_active=data.is_active,
        )
        self.session.add(item)
        await self.session.flush()
        await self._replace_option_services(item, masters)
        if data.show_sub_services:
            item.show_sub_services = True
            if data.sub_service_ids:
                sub_masters = await self._require_sub_services(data.sub_service_ids)
            else:
                sub_masters = await self._sub_services_for_masters(masters)
            await self._replace_option_sub_services(item, sub_masters)
        else:
            item.show_sub_services = False
            await self._replace_option_sub_services(item, [])
        await self._sync_menu(item, grant_permissions=True)
        loaded = await self.option_repo.get_by_id(item.id)
        return await self._option_to_read(loaded)  # type: ignore[arg-type]

    async def update_option(
        self, option_id: str, data: SingleServiceOpdOptionUpdate
    ) -> SingleServiceOpdOptionRead:
        item = await self.option_repo.get_by_id(option_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Option not found")
        payload = data.model_dump(exclude_unset=True)
        if "name" in payload and payload["name"]:
            other = await self.option_repo.get_by_name(payload["name"])
            if other and other.id != item.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail="Option name already exists"
                )
            item.name = payload["name"].strip()
        current_service_ids = [link.service_id for link in (item.services or [])]
        if not current_service_ids and item.service_id:
            current_service_ids = [item.service_id]
        new_service_ids = payload.get("service_ids") if "service_ids" in payload else None
        services_changed = (
            new_service_ids is not None and set(new_service_ids) != set(current_service_ids)
        )
        show_value = payload.get("show_sub_services") if "show_sub_services" in payload else None
        show_changed = show_value is not None and bool(show_value) != bool(item.show_sub_services)
        sub_ids_provided = "sub_service_ids" in payload and payload["sub_service_ids"] is not None
        option_masters: list[PatientServiceMaster] | None = None
        if "service_ids" in payload and payload["service_ids"]:
            option_masters = await self._require_services(payload["service_ids"])
            primary = option_masters[0]
            item.service_id = primary.id
            item.service_name = primary.name
            await self._replace_option_services(item, option_masters)
        if show_value is not None:
            item.show_sub_services = bool(show_value)
        if item.show_sub_services:
            if sub_ids_provided and payload["sub_service_ids"]:
                sub_masters = await self._require_sub_services(payload["sub_service_ids"])
                await self._replace_option_sub_services(item, sub_masters)
            elif show_changed or services_changed:
                if option_masters is None:
                    option_masters = await self._option_service_masters(item)
                sub_masters = await self._sub_services_for_masters(option_masters)
                await self._replace_option_sub_services(item, sub_masters)
            elif sub_ids_provided:
                await self._replace_option_sub_services(item, [])
            else:
                if option_masters is None:
                    option_masters = await self._option_service_masters(item)
                catalog = await self._sub_services_for_masters(option_masters)
                linked_ids = {link.sub_service_id for link in (item.sub_services or [])}
                if any(master.id not in linked_ids for master in catalog):
                    existing_masters = [
                        link.sub_service
                        for link in (item.sub_services or [])
                        if link.sub_service
                    ]
                    merged = existing_masters + [
                        master for master in catalog if master.id not in linked_ids
                    ]
                    await self._replace_option_sub_services(item, merged)
        elif show_changed or sub_ids_provided or services_changed:
            await self._replace_option_sub_services(item, [])
        if "doctor_id" in payload and payload["doctor_id"]:
            doctor = await self._require_doctor(payload["doctor_id"])
            item.doctor_id = doctor.id
        if "use_patient_id" in payload and payload["use_patient_id"] is not None:
            item.use_patient_id = payload["use_patient_id"]
        if "services_start_unselected" in payload and payload["services_start_unselected"] is not None:
            item.services_start_unselected = payload["services_start_unselected"]
        if "default_rate" in payload and payload["default_rate"] is not None:
            item.default_rate = float(payload["default_rate"])
        if "bill_prefix" in payload and payload["bill_prefix"]:
            prefix = payload["bill_prefix"].strip().upper()
            self._validate_prefix(prefix)
            other = await self.option_repo.get_by_prefix(prefix)
            if other and other.id != item.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail="Bill prefix already used"
                )
            item.bill_prefix = prefix
        if "is_active" in payload and payload["is_active"] is not None:
            item.is_active = payload["is_active"]
        if "sort_order" in payload and payload["sort_order"] is not None:
            item.sort_order = int(payload["sort_order"])
        await self.session.flush()
        await self._sync_menu(item, grant_permissions=False)
        loaded = await self.option_repo.get_by_id(item.id)
        return await self._option_to_read(loaded)  # type: ignore[arg-type]

    async def reorder_options(self, option_ids: list[str]) -> list[SingleServiceOpdOptionRead]:
        """Apply list order as sort_order (0..n) and keep Billing menu order in sync."""
        existing = {item.id: item for item in await self.option_repo.list_all()}
        unknown = [oid for oid in option_ids if oid not in existing]
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more billing options were not found",
            )
        if len(option_ids) != len(existing):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reorder list must include every billing option",
            )
        for index, option_id in enumerate(option_ids):
            item = existing[option_id]
            if item.sort_order != index:
                item.sort_order = index
            await self._sync_menu(item, grant_permissions=False)
        await self.session.flush()
        reads: list[SingleServiceOpdOptionRead] = []
        for oid in option_ids:
            reads.append(await self._option_to_read(existing[oid]))
        return reads

    async def delete_option(self, option_id: str) -> SingleServiceOpdOptionRead:
        item = await self.option_repo.get_by_id(option_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Option not found")
        snapshot = await self._option_to_read(item)
        bill_count = await self.bill_repo.count_for_option(option_id)
        if bill_count:
            item.is_active = False
            await self._set_generated_menu_active(item.menu_code, False)
            await self.session.flush()
            return snapshot
        await self._remove_generated_menu(item.menu_code)
        await self.session.delete(item)
        await self.session.flush()
        return snapshot

    async def create_bill(
        self, data: SingleServiceOpdBillCreate, *, user_id: str | None
    ) -> SingleServiceOpdBillRead:
        option = await self.option_repo.get_by_id(data.option_id)
        if not option or not option.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Billing option not found")
        await self._ensure_sub_service_links(option)
        doctor = await self._optional_doctor(data.doctor_id)

        services, line_rates = await self._bill_services_and_rates(
            option,
            lines=data.lines,
            service_ids=data.service_ids,
            service_id=data.service_id,
            total=Decimal(str(data.rate or 0)),
        )
        patient_id, patient_no, patient_name = await self._resolve_patient(option, data)
        payment_mode_id, payment_mode_name = await self._resolve_payment_mode(data.payment_mode_id)
        bill_no = await self.bill_no_svc.generate_single_service_opd_no(
            option.id,
            option.bill_prefix,
            data.bill_date,
        )
        bill = SingleServiceOpdBill(
            bill_no=bill_no,
            bill_date=data.bill_date,
            option_id=option.id,
            patient_id=patient_id,
            patient_no=patient_no,
            patient_name=patient_name,
            doctor_id=doctor.id if doctor else None,
            service_id=services[0][0].id,
            service_name=self._summary_service_name(services),
            rate=float(sum(line_rates, Decimal("0"))),
            payment_mode_id=payment_mode_id,
            payment_mode_name=payment_mode_name,
            created_by_user_id=user_id,
        )
        self.session.add(bill)
        await self.session.flush()
        await self._replace_bill_lines(bill, services, line_rates)
        loaded = await self.bill_repo.get_by_id(bill.id)
        return self._bill_to_read(loaded)  # type: ignore[arg-type]

    async def update_bill(
        self, bill_id: str, data: SingleServiceOpdBillUpdate
    ) -> SingleServiceOpdBillRead:
        bill = await self.bill_repo.get_by_id(bill_id)
        if not bill or not bill.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found")
        option = await self.option_repo.get_by_id(bill.option_id)
        if not option:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Billing option not found")
        await self._ensure_sub_service_links(option)

        payload = data.model_dump(exclude_unset=True)
        if "bill_date" in payload and payload["bill_date"] is not None:
            bill.bill_date = payload["bill_date"]
        if "doctor_id" in payload:
            doctor = await self._optional_doctor(payload.get("doctor_id"))
            bill.doctor_id = doctor.id if doctor else None
        services_changed = bool(payload.get("lines")) or "service_ids" in payload or (
            "service_id" in payload and payload["service_id"]
        )
        selected: list[tuple[PatientServiceMaster, PatientServiceSubMaster | None]] | None = None
        line_rates: list[Decimal] | None = None
        if services_changed:
            selected, line_rates = await self._bill_services_and_rates(
                option,
                lines=payload.get("lines"),
                service_ids=payload.get("service_ids"),
                service_id=payload.get("service_id") or bill.service_id,
                total=Decimal(str(payload.get("rate") if payload.get("rate") is not None else bill.rate)),
            )
            bill.service_id = selected[0][0].id
            bill.service_name = self._summary_service_name(selected)
            bill.rate = float(sum(line_rates, Decimal("0")))
        elif "rate" in payload and payload["rate"] is not None:
            bill.rate = float(payload["rate"])
        if selected is not None and line_rates is not None:
            await self._replace_bill_lines(bill, selected, line_rates)
        if "payment_mode_id" in payload:
            payment_mode_id, payment_mode_name = await self._resolve_payment_mode(
                payload.get("payment_mode_id")
            )
            bill.payment_mode_id = payment_mode_id
            bill.payment_mode_name = payment_mode_name

        # Patient updates — honour option mode when any patient field is present.
        touching_patient = any(
            key in payload for key in ("patient_id", "patient_no", "patient_name")
        )
        if touching_patient:
            pseudo = SingleServiceOpdBillCreate(
                option_id=option.id,
                bill_date=bill.bill_date,
                doctor_id=bill.doctor_id,
                patient_id=payload.get("patient_id", bill.patient_id),
                patient_no=payload.get("patient_no", bill.patient_no),
                patient_name=payload.get("patient_name", bill.patient_name or ""),
                service_id=bill.service_id,
                rate=Decimal(str(bill.rate)),
            )
            patient_id, patient_no, patient_name = await self._resolve_patient(option, pseudo)
            bill.patient_id = patient_id
            bill.patient_no = patient_no
            bill.patient_name = patient_name

        await self.session.flush()
        loaded = await self.bill_repo.get_by_id(bill_id)
        return self._bill_to_read(loaded)  # type: ignore[arg-type]

    async def list_bills(self, option_id: str, bill_date: date) -> list[SingleServiceOpdBillRead]:
        option = await self.option_repo.get_by_id(option_id)
        if not option:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Billing option not found")
        bills = await self.bill_repo.list_for_option_on_date(option_id, bill_date)
        return [self._bill_to_read(bill) for bill in bills]

    async def get_bill(self, bill_id: str) -> SingleServiceOpdBillRead:
        bill = await self.bill_repo.get_by_id(bill_id)
        if not bill or not bill.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found")
        return self._bill_to_read(bill)

    async def search_bills(self, *, option_id: str, query: str) -> list[SingleServiceOpdBillRead]:
        text = query.strip()
        if not text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Enter a bill number or name"
            )
        option = await self.option_repo.get_by_id(option_id)
        if not option:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Billing option not found")
        bills = await self.bill_repo.search(option_id, text)
        return [self._bill_to_read(bill) for bill in bills]

    async def build_report(
        self,
        *,
        option_id: str,
        from_date: date,
        to_date: date,
    ) -> SingleServiceOpdBillReportRead:
        if from_date > to_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="From date cannot be after To date",
            )
        option = await self.option_repo.get_by_id(option_id)
        if not option:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Billing option not found")
        bills = await self.bill_repo.list_by_option_and_dates(option_id, from_date, to_date)
        rows = [
            SingleServiceOpdBillReportRow(
                serial_no=index,
                bill_id=bill.id,
                bill_no=bill.bill_no,
                bill_date=bill.bill_date,
                patient_name=bill.patient_name,
                amount=Decimal(str(bill.rate)),
            )
            for index, bill in enumerate(bills, start=1)
        ]
        grand_total = sum((row.amount for row in rows), Decimal("0"))
        return SingleServiceOpdBillReportRead(
            option_id=option.id,
            option_name=option.name,
            from_date=from_date,
            to_date=to_date,
            rows=rows,
            grand_total=grand_total,
        )

    async def cancel_bill(self, bill_id: str) -> SingleServiceOpdBillRead:
        bill = await self.bill_repo.get_by_id(bill_id)
        if not bill or not bill.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found")
        bill.is_active = False
        await self.session.flush()
        return self._bill_to_read(bill)

    async def _resolve_patient(
        self, option: SingleServiceOpdOption, data: SingleServiceOpdBillCreate
    ) -> tuple[str | None, str | None, str]:
        if option.use_patient_id:
            patient_no = (data.patient_no or "").strip()
            patient = None
            if data.patient_id:
                patient = await self.patient_repo.get_by_id(data.patient_id)
            if patient is None and patient_no:
                patient = await self.patient_repo.get_by_patient_no(patient_no)
            if patient is None or not patient.is_active:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
            return patient.id, patient.patient_no, patient.full_name
        name = (data.patient_name or "").strip()
        if not name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Patient name is required"
            )
        return None, None, name

    async def _require_services(self, service_ids: list[str]) -> list[PatientServiceMaster]:
        if not service_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="At least one service is required"
            )
        masters: list[PatientServiceMaster] = []
        seen: set[str] = set()
        for service_id in service_ids:
            if service_id in seen:
                continue
            seen.add(service_id)
            service = await self.session.get(PatientServiceMaster, service_id)
            if not service or not service.is_active:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found")
            masters.append(service)
        return masters

    async def _require_sub_services(self, sub_service_ids: list[str]) -> list[PatientServiceSubMaster]:
        if not sub_service_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one sub service is required",
            )
        masters: list[PatientServiceSubMaster] = []
        seen: set[str] = set()
        for sub_service_id in sub_service_ids:
            if sub_service_id in seen:
                continue
            seen.add(sub_service_id)
            sub_service = await self.session.get(PatientServiceSubMaster, sub_service_id)
            if not sub_service or not sub_service.is_active:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Sub service not found"
                )
            masters.append(sub_service)
        return masters

    async def _sub_services_for_service_ids(
        self, service_ids: list[str]
    ) -> list[PatientServiceSubMaster]:
        if not service_ids:
            return []
        result = await self.session.execute(
            select(PatientServiceSubMaster).where(
                PatientServiceSubMaster.service_id.in_(service_ids),
                PatientServiceSubMaster.is_active == True,  # noqa: E712
            )
        )
        return list(result.scalars().all())

    async def _option_service_masters(
        self, option: SingleServiceOpdOption
    ) -> list[PatientServiceMaster]:
        ids = [link.service_id for link in (option.services or [])]
        if not ids and option.service_id:
            ids = [option.service_id]
        if not ids:
            return []
        result = await self.session.execute(
            select(PatientServiceMaster).where(PatientServiceMaster.id.in_(ids))
        )
        by_id = {master.id: master for master in result.scalars().all()}
        return [by_id[sid] for sid in ids if sid in by_id]

    async def _sub_services_for_masters(
        self, masters: list[PatientServiceMaster]
    ) -> list[PatientServiceSubMaster]:
        if not masters:
            return []
        service_ids = [master.id for master in masters]
        result = await self.session.execute(
            select(PatientServiceSubMaster)
            .where(
                PatientServiceSubMaster.service_id.in_(service_ids),
                PatientServiceSubMaster.is_active == True,  # noqa: E712
            )
            .order_by(PatientServiceSubMaster.service_id, PatientServiceSubMaster.code)
        )
        seen: set[str] = set()
        masters_out: list[PatientServiceSubMaster] = []
        for master in result.scalars().all():
            if master.id in seen:
                continue
            seen.add(master.id)
            masters_out.append(master)
        return masters_out

    async def _require_doctor(self, doctor_id: str) -> Doctor:
        doctor = await self.session.get(Doctor, doctor_id)
        if not doctor or not doctor.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")
        return doctor

    async def _optional_doctor(self, doctor_id: str | None) -> Doctor | None:
        if not doctor_id:
            return None
        return await self._require_doctor(doctor_id)

    async def _replace_option_services(
        self, option: SingleServiceOpdOption, masters: list[PatientServiceMaster]
    ) -> None:
        await self.session.execute(
            delete(SingleServiceOpdOptionService).where(
                SingleServiceOpdOptionService.option_id == option.id
            )
        )
        await self.session.flush()
        for index, master in enumerate(masters):
            self.session.add(
                SingleServiceOpdOptionService(
                    option_id=option.id,
                    service_id=master.id,
                    sort_order=index,
                )
            )
        await self.session.flush()
        # Drop any cached collection so the next load sees the new rows.
        self.session.expire(option, ["services"])

    async def _replace_option_sub_services(
        self, option: SingleServiceOpdOption, masters: list[PatientServiceSubMaster]
    ) -> None:
        await self.session.execute(
            delete(SingleServiceOpdOptionSubService).where(
                SingleServiceOpdOptionSubService.option_id == option.id
            )
        )
        await self.session.flush()
        for index, master in enumerate(masters):
            self.session.add(
                SingleServiceOpdOptionSubService(
                    option_id=option.id,
                    sub_service_id=master.id,
                    sort_order=index,
                )
            )
        await self.session.flush()
        self.session.expire(option, ["sub_services"])

    def _allowed_services(
        self, option: SingleServiceOpdOption
    ) -> dict[str, PatientServiceMaster | None]:
        allowed = {link.service_id: link.service for link in (option.services or [])}
        if not allowed and option.service_id:
            allowed = {option.service_id: option.service}
        return allowed

    def _allowed_sub_services(
        self, option: SingleServiceOpdOption
    ) -> dict[str, PatientServiceSubMaster | None]:
        allowed = {link.sub_service_id: link.sub_service for link in (option.sub_services or [])}
        return allowed

    async def _bill_services_and_rates(
        self,
        option: SingleServiceOpdOption,
        *,
        lines: list | None,
        service_ids: list[str] | None,
        service_id: str | None,
        total: Decimal,
    ) -> tuple[list[tuple[PatientServiceMaster, PatientServiceSubMaster | None]], list[Decimal]]:
        written: list[tuple[str, str | None, Decimal]] = []
        for raw in lines or []:
            if isinstance(raw, dict):
                sid = str(raw.get("service_id") or "").strip()
                sub_sid = str(raw.get("sub_service_id") or "").strip() or None
                amount = Decimal(str(raw.get("rate") or 0))
            else:
                sid = str(getattr(raw, "service_id", "") or "").strip()
                sub_sid = str(getattr(raw, "sub_service_id", "") or "").strip() or None
                amount = Decimal(str(getattr(raw, "rate", 0) or 0))
            if sid:
                written.append((sid, sub_sid, amount))
        if written:
            entries = await self._resolve_bill_entries(
                option,
                [(sid, sub_sid) for sid, sub_sid, _amount in written],
                [sid for sid, sub_sid, _amount in written if not sub_sid],
                service_id,
            )
            rate_by_key = {(sid, sub_sid): amount for sid, sub_sid, amount in written}
            rates = []
            for service, sub_service in entries:
                key = (service.id, sub_service.id if sub_service else None)
                rates.append(rate_by_key.get(key, Decimal("0")))
            return entries, rates
        entries = await self._resolve_bill_entries(option, [], service_ids, service_id)
        return entries, self._split_line_rates(entries, total)

    async def _resolve_bill_entries(
        self,
        option: SingleServiceOpdOption,
        picked: list[tuple[str, str | None]] | None = None,
        service_ids: list[str] | None = None,
        service_id: str | None = None,
    ) -> list[tuple[PatientServiceMaster, PatientServiceSubMaster | None]]:
        if option.show_sub_services:
            allowed_subs = self._allowed_sub_services(option)
            if allowed_subs:
                entries: list[tuple[PatientServiceMaster, PatientServiceSubMaster | None]] = []
                seen: set[tuple[str, str | None]] = set()
                for raw in picked or []:
                    sid, sub_sid = raw
                    sid = str(sid or "").strip()
                    sub_sid = str(sub_sid or "").strip() or None
                    key = (sid, sub_sid)
                    if key in seen:
                        continue
                    if sub_sid:
                        seen.add(key)
                        entries.append(await self._resolve_picked_sub_service(allowed_subs, sub_sid))
                    elif sid:
                        seen.add(key)
                        entries.append((await self._resolve_picked_service(option, sid), None))
                if not entries and service_id:
                    raw_id = str(service_id).strip()
                    if raw_id in allowed_subs:
                        entries.append(await self._resolve_picked_sub_service(allowed_subs, raw_id))
                    elif raw_id:
                        entries.append((await self._resolve_picked_service(option, raw_id), None))
                if not entries:
                    for raw in service_ids or []:
                        sid = str(raw or "").strip()
                        if sid:
                            entries.append((await self._resolve_picked_service(option, sid), None))
                if not entries:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Select at least one service",
                    )
                return entries
        # Non sub-service mode: pick plain services (also fallback when
        # show_sub_services is on but no sub services are linked to the option).
        allowed = self._allowed_services(option)
        ids: list[str] = []
        for sid, _sub_sid in picked or []:
            sid = str(sid or "").strip()
            if sid and sid not in ids:
                ids.append(sid)
        for raw in service_ids or []:
            sid = str(raw or "").strip()
            if sid and sid not in ids:
                ids.append(sid)
        if not ids and service_id:
            ids.append(str(service_id).strip())
        if not ids and len(allowed) == 1:
            ids.append(next(iter(allowed)))
        if not ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Select at least one service",
            )
        entries = []
        for sid in ids:
            entries.append((await self._resolve_picked_service(option, sid), None))
        return entries

    async def _resolve_picked_service(
        self, option: SingleServiceOpdOption, service_id: str
    ) -> PatientServiceMaster:
        allowed = self._allowed_services(option)
        if service_id not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected service is not part of this billing option",
            )
        service = allowed[service_id]
        if service is None:
            service = await self.session.get(PatientServiceMaster, service_id)
        if not service or not service.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found")
        return service

    async def _resolve_picked_sub_service(
        self,
        allowed: dict[str, PatientServiceSubMaster | None],
        sub_service_id: str,
    ) -> tuple[PatientServiceMaster, PatientServiceSubMaster]:
        if sub_service_id not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected sub service is not part of this billing option",
            )
        sub_service = allowed[sub_service_id]
        if sub_service is None:
            sub_service = await self.session.get(PatientServiceSubMaster, sub_service_id)
        if not sub_service or not sub_service.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Sub service not found"
            )
        service = sub_service.service or await self.session.get(
            PatientServiceMaster, sub_service.service_id
        )
        if not service or not service.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Parent service not found"
            )
        return service, sub_service

    @staticmethod
    def _summary_service_name(
        entries: list[tuple[PatientServiceMaster, PatientServiceSubMaster | None]]
    ) -> str:
        parts = []
        for service, sub_service in entries:
            name = sub_service.name if sub_service else service.name
            parts.append(name)
        text = ", ".join(part for part in parts if part)
        return (text or "Service")[:200]

    @staticmethod
    def _split_line_rates(
        entries: list[tuple[PatientServiceMaster, PatientServiceSubMaster | None]],
        total: Decimal,
    ) -> list[Decimal]:
        """Line amounts that add up to the amount collected on the bill."""
        total = Decimal(str(total or 0)).quantize(Decimal("0.01"))
        if not entries:
            return []
        if len(entries) == 1:
            return [total]
        catalog = [
            Decimal(str((sub or service).rate or 0)) for service, sub in entries
        ]
        catalog_sum = sum(catalog, Decimal("0"))
        if catalog_sum == total:
            return [amount.quantize(Decimal("0.01")) for amount in catalog]
        if catalog_sum == 0:
            share = (total / len(entries)).quantize(Decimal("0.01"))
            rates = [share] * (len(entries) - 1)
            rates.append((total - share * (len(entries) - 1)).quantize(Decimal("0.01")))
            return rates
        rates: list[Decimal] = []
        running = Decimal("0")
        for index, amount in enumerate(catalog):
            if index == len(catalog) - 1:
                rates.append((total - running).quantize(Decimal("0.01")))
            else:
                part = (total * amount / catalog_sum).quantize(Decimal("0.01"))
                rates.append(part)
                running += part
        return rates

    async def _replace_bill_lines(
        self,
        bill: SingleServiceOpdBill,
        entries: list[tuple[PatientServiceMaster, PatientServiceSubMaster | None]],
        rates: list[Decimal],
    ) -> None:
        await self.session.execute(
            delete(SingleServiceOpdBillLine).where(SingleServiceOpdBillLine.bill_id == bill.id)
        )
        await self.session.flush()
        for index, (service, sub_service) in enumerate(entries):
            rate = rates[index] if index < len(rates) else Decimal("0")
            self.session.add(
                SingleServiceOpdBillLine(
                    bill_id=bill.id,
                    service_id=service.id,
                    sub_service_id=sub_service.id if sub_service else None,
                    service_name=(sub_service.name if sub_service else service.name),
                    rate=float(rate),
                    sort_order=index,
                )
            )
        await self.session.flush()
        self.session.expire(bill, ["lines"])

    async def _cash_payment_mode(self) -> tuple[str | None, str]:
        result = await self.session.execute(
            select(PaymentMode)
            .where(PaymentMode.is_active.is_(True), PaymentMode.is_cash.is_(True))
            .order_by(PaymentMode.sort_order, PaymentMode.name)
        )
        mode = result.scalars().first()
        if mode:
            return mode.id, mode.name
        return None, "Cash"

    async def _resolve_payment_mode(self, payment_mode_id: str | None) -> tuple[str | None, str]:
        if payment_mode_id:
            mode = await self.session.get(PaymentMode, payment_mode_id)
            if not mode or not mode.is_active:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Payment mode not found"
                )
            return mode.id, mode.name
        return await self._cash_payment_mode()

    @staticmethod
    def _validate_prefix(prefix: str) -> None:
        if not re.fullmatch(r"[A-Z0-9]{1,10}", prefix):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Bill prefix must be 1–10 letters or digits",
            )

    async def _unique_prefix(self, prefix: str) -> str:
        base = re.sub(r"[^A-Z0-9]", "", (prefix or "SSO").upper())[:6] or "SSO"
        candidate = base
        suffix = 2
        while await self.option_repo.get_by_prefix(candidate):
            tail = str(suffix)
            candidate = f"{base[: 10 - len(tail)]}{tail}"
            suffix += 1
        self._validate_prefix(candidate)
        return candidate

    async def _menu_code_for_create(self, name: str, requested: str | None) -> str:
        """Bind a new option to an existing sidebar menu when that menu has no setup row."""
        if requested and requested.strip():
            code = requested.strip().lower()[:80]
            if not code.startswith(MENU_CODE_PREFIX):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Menu code must belong to a Single Service OPD menu",
                )
            if await self.option_repo.get_by_menu(code):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="That menu is already used by another billing option",
                )
            menu = (
                await self.session.execute(select(Menu).where(Menu.code == code))
            ).scalar_one_or_none()
            if menu is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Billing menu not found",
                )
            return code
        return await self._unique_menu_code(suggest_menu_code(name))

    async def _unique_menu_code(self, menu_code: str) -> str:
        candidate = menu_code[:80]
        suffix = 2
        while True:
            taken_option = await self.option_repo.get_by_menu(candidate)
            menu_result = await self.session.execute(select(Menu).where(Menu.code == candidate))
            menu = menu_result.scalar_one_or_none()
            # A menu left behind by the other software (or a cleared setup) can be reused.
            if taken_option is None and (
                menu is None or (menu.code or "").startswith(MENU_CODE_PREFIX)
            ):
                return candidate
            tail = f"_{suffix}"
            candidate = f"{menu_code[: 80 - len(tail)]}{tail}"
            suffix += 1

    async def _sync_menu(self, option: SingleServiceOpdOption, *, grant_permissions: bool) -> None:
        parent_result = await self.session.execute(select(Menu).where(Menu.code == "billing"))
        parent = parent_result.scalar_one_or_none()
        if parent is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Billing menu is not available",
            )
        menu_result = await self.session.execute(select(Menu).where(Menu.code == option.menu_code))
        menu = menu_result.scalar_one_or_none()
        if menu is None:
            menu = Menu(
                code=option.menu_code,
                label=option.name,
                parent_id=parent.id,
                sort_order=100 + option.sort_order,
                legacy_form="SSO",
                module=get_product_name(),
                is_active=option.is_active,
            )
            self.session.add(menu)
            await self.session.flush()
        else:
            menu.label = option.name
            menu.parent_id = parent.id
            menu.sort_order = 100 + option.sort_order
            menu.legacy_form = menu.legacy_form or "SSO"
            menu.module = get_product_name()
            menu.is_active = option.is_active
            await self.session.flush()
        if grant_permissions:
            await self._copy_opd_permissions(menu.id)

    async def _set_generated_menu_active(self, menu_code: str, active: bool) -> None:
        if not (menu_code or "").startswith(MENU_CODE_PREFIX):
            return
        result = await self.session.execute(select(Menu).where(Menu.code == menu_code))
        menu = result.scalar_one_or_none()
        if menu is not None:
            menu.is_active = active

    async def _remove_generated_menu(self, menu_code: str) -> None:
        if not (menu_code or "").startswith(MENU_CODE_PREFIX):
            return
        result = await self.session.execute(select(Menu).where(Menu.code == menu_code))
        menu = result.scalar_one_or_none()
        if menu is None:
            return
        await self.session.execute(
            delete(RoleMenuPermission).where(RoleMenuPermission.menu_id == menu.id)
        )
        await self.session.delete(menu)

    async def _copy_opd_permissions(self, menu_id: str) -> None:
        opd_result = await self.session.execute(select(Menu).where(Menu.code == "opd_bill"))
        opd = opd_result.scalar_one_or_none()
        if opd is None:
            return
        perm_result = await self.session.execute(
            select(RoleMenuPermission).where(RoleMenuPermission.menu_id == opd.id)
        )
        existing_result = await self.session.execute(
            select(RoleMenuPermission.role_id).where(RoleMenuPermission.menu_id == menu_id)
        )
        already = set(existing_result.scalars().all())
        for perm in perm_result.scalars().all():
            if perm.role_id in already:
                continue
            self.session.add(
                RoleMenuPermission(
                    role_id=perm.role_id,
                    menu_id=menu_id,
                    can_view=perm.can_view,
                    can_create=perm.can_create,
                    can_update=perm.can_update,
                    can_delete=perm.can_delete,
                )
            )
        await self.session.flush()
