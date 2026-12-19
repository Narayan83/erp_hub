from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.models.patient_service_master import PatientServiceMaster
from modules.hospital.hms.models.patient_service_sub_master import PatientServiceSubMaster
from modules.hospital.hms.repositories.patient_service_sub_master import (
    PatientServiceSubMasterRepository,
)
from modules.hospital.hms.schemas.patient_service_sub_master import (
    PatientServiceSubMasterCreate,
    PatientServiceSubMasterRead,
    PatientServiceSubMasterUpdate,
)


class PatientServiceSubMasterService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = PatientServiceSubMasterRepository(session)

    def _to_read(self, item: PatientServiceSubMaster) -> PatientServiceSubMasterRead:
        read = PatientServiceSubMasterRead.model_validate(item)
        if item.service:
            read = read.model_copy(
                update={
                    "service_code": item.service.code,
                    "service_name": item.service.name,
                }
            )
        return read

    async def _generate_code(self, service_id: str, name: str) -> str:
        base = "".join(ch for ch in (name or "").upper() if ch.isalnum())[:28] or "SUB"
        code = base
        n = 1
        while True:
            existing = await self.repo.get_by_code(service_id, code)
            if not existing or not existing.is_active:
                return code
            code = f"{base}-{n}"[:30]
            n += 1

    async def list_sub_services(
        self, *, service_id: str | None = None, active_only: bool = True
    ) -> list[PatientServiceSubMasterRead]:
        items = await self.repo.list_all(service_id=service_id, active_only=active_only)
        return [self._to_read(item) for item in items]

    async def get_sub_service(self, sub_id: str) -> PatientServiceSubMasterRead:
        item = await self.repo.get_by_id(sub_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sub service not found")
        return self._to_read(item)

    async def create_sub_service(self, data: PatientServiceSubMasterCreate) -> PatientServiceSubMasterRead:
        service = (
            await self.session.execute(
                select(PatientServiceMaster).where(PatientServiceMaster.id == data.service_id)
            )
        ).scalar_one_or_none()
        if not service or not service.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Parent service not found"
            )
        code = (data.code or "").strip().upper()
        if not code:
            code = await self._generate_code(data.service_id, data.name)
        existing = await self.repo.get_by_code(data.service_id, code)
        if existing:
            if existing.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail="Sub service code already exists"
                )
            existing.name = data.name.strip()
            existing.code = code
            existing.rate = float(data.rate)
            existing.service_charge = float(data.service_charge)
            existing.close_date = None if data.is_active else data.close_date
            existing.is_active = True
            await self.session.flush()
            loaded = await self.repo.get_by_id(existing.id)
            return self._to_read(loaded)  # type: ignore[arg-type]

        item = PatientServiceSubMaster(
            service_id=data.service_id,
            code=code,
            name=data.name.strip(),
            rate=float(data.rate),
            service_charge=float(data.service_charge),
            close_date=None if data.is_active else data.close_date,
            is_active=data.is_active,
        )
        self.session.add(item)
        await self.session.flush()
        loaded = await self.repo.get_by_id(item.id)
        return self._to_read(loaded)  # type: ignore[arg-type]

    async def update_sub_service(
        self, sub_id: str, data: PatientServiceSubMasterUpdate
    ) -> PatientServiceSubMasterRead:
        item = await self.repo.get_by_id(sub_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sub service not found")

        payload = data.model_dump(exclude_unset=True)
        if "code" in payload and payload["code"]:
            other = await self.repo.get_by_code(item.service_id, payload["code"].upper())
            if other and other.id != item.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Sub service code already exists",
                )
            item.code = payload["code"].upper()
        if "name" in payload and payload["name"]:
            item.name = payload["name"].strip()
        if "rate" in payload and payload["rate"] is not None:
            item.rate = float(payload["rate"])
        if "service_charge" in payload and payload["service_charge"] is not None:
            item.service_charge = float(payload["service_charge"])
        if "close_date" in payload:
            item.close_date = payload["close_date"]
        if "is_active" in payload and payload["is_active"] is not None:
            item.is_active = bool(payload["is_active"])
            if item.is_active:
                item.close_date = None
        await self.session.flush()
        loaded = await self.repo.get_by_id(item.id)
        return self._to_read(loaded)  # type: ignore[arg-type]

    async def delete_sub_service(self, sub_id: str) -> PatientServiceSubMasterRead:
        item = await self.repo.get_by_id(sub_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sub service not found")
        item.is_active = False
        item.close_date = date.today()
        await self.session.flush()
        loaded = await self.repo.get_by_id(item.id)
        return self._to_read(loaded)  # type: ignore[arg-type]
