from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.models.district import District
from modules.hospital.hms.repositories.base import BaseRepository


class DistrictRepository(BaseRepository[District]):
    model = District

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def list_active(self) -> list[District]:
        result = await self.session.execute(
            select(District).where(District.is_active.is_(True)).order_by(District.name, District.code)
        )
        return list(result.scalars().all())

    async def get_by_code(self, code: str) -> District | None:
        result = await self.session.execute(select(District).where(District.code == code))
        return result.scalar_one_or_none()
