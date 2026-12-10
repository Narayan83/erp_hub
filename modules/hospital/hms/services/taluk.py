from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.models.taluk import Taluk
from modules.hospital.hms.repositories.district import DistrictRepository
from modules.hospital.hms.repositories.taluk import TalukRepository
from modules.hospital.hms.schemas.taluk import TalukCreate, TalukRead, TalukUpdate


class TalukService:
    def __init__(self, session: AsyncSession):
        self.repo = TalukRepository(session)
        self.districts = DistrictRepository(session)

    async def _read(self, item: Taluk) -> TalukRead:
        loaded = item if "district" in item.__dict__ else await self.repo.get_loaded(item.id)
        if loaded is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Taluk not found")
        return TalukRead.model_validate(loaded)

    async def _require_district(self, district_id: str) -> None:
        district = await self.districts.get_by_id(district_id)
        if not district or not district.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select a district")

    async def list_taluks(self) -> list[TalukRead]:
        items = await self.repo.list_active()
        return [TalukRead.model_validate(item) for item in items]

    async def create_taluk(self, data: TalukCreate) -> TalukRead:
        await self._require_district(data.district_id)
        raw_code = (data.code or "").strip()
        code = raw_code.upper() if raw_code else await self.repo.next_numeric_code()
        existing = await self.repo.get_by_code(code)
        if existing:
            if existing.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Taluk code already exists",
                )
            existing.name = data.name.strip()
            existing.district_id = data.district_id
            existing.is_active = True
            await self.repo.session.flush()
            loaded = await self.repo.get_loaded(existing.id)
            return await self._read(loaded or existing)

        item = Taluk(
            code=code,
            name=data.name.strip(),
            district_id=data.district_id,
            is_active=data.is_active,
        )
        self.repo.session.add(item)
        await self.repo.session.flush()
        loaded = await self.repo.get_loaded(item.id)
        return await self._read(loaded or item)

    async def update_taluk(self, taluk_id: str, data: TalukUpdate) -> TalukRead:
        item = await self.repo.get_by_id(taluk_id)
        if not item or not item.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Taluk not found")
        changes = data.model_dump(exclude_unset=True)
        if "district_id" in changes and changes["district_id"]:
            await self._require_district(changes["district_id"])
        for field, value in changes.items():
            if field == "name" and isinstance(value, str):
                value = value.strip()
            setattr(item, field, value)
        await self.repo.session.flush()
        loaded = await self.repo.get_loaded(item.id)
        return await self._read(loaded or item)

    async def delete_taluk(self, taluk_id: str) -> TalukRead:
        item = await self.repo.get_loaded(taluk_id)
        if not item or not item.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Taluk not found")
        read = TalukRead.model_validate(item).model_copy(update={"is_active": False})
        item.is_active = False
        await self.repo.session.flush()
        return read
