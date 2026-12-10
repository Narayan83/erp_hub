from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.models.district import District
from modules.hospital.hms.repositories.district import DistrictRepository
from modules.hospital.hms.schemas.district import DistrictCreate, DistrictRead, DistrictUpdate


class DistrictService:
    def __init__(self, session: AsyncSession):
        self.repo = DistrictRepository(session)

    async def list_districts(self) -> list[DistrictRead]:
        items = await self.repo.list_active()
        return [DistrictRead.model_validate(item) for item in items]

    async def create_district(self, data: DistrictCreate) -> DistrictRead:
        raw_code = (data.code or "").strip()
        code = raw_code.upper() if raw_code else await self.repo.next_numeric_code()
        existing = await self.repo.get_by_code(code)
        if existing:
            if existing.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="District code already exists",
                )
            existing.name = data.name.strip()
            existing.is_active = True
            await self.repo.session.flush()
            await self.repo.session.refresh(existing)
            return DistrictRead.model_validate(existing)

        item = District(code=code, name=data.name.strip(), is_active=data.is_active)
        self.repo.session.add(item)
        await self.repo.session.flush()
        await self.repo.session.refresh(item)
        return DistrictRead.model_validate(item)

    async def update_district(self, district_id: str, data: DistrictUpdate) -> DistrictRead:
        item = await self.repo.get_by_id(district_id)
        if not item or not item.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="District not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            if field == "name" and isinstance(value, str):
                value = value.strip()
            setattr(item, field, value)
        await self.repo.session.flush()
        await self.repo.session.refresh(item)
        return DistrictRead.model_validate(item)

    async def delete_district(self, district_id: str) -> DistrictRead:
        item = await self.repo.get_by_id(district_id)
        if not item or not item.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="District not found")
        item.is_active = False
        await self.repo.session.flush()
        await self.repo.session.refresh(item)
        return DistrictRead.model_validate(item)
