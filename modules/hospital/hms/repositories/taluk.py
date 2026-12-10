from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from modules.hospital.hms.models.taluk import Taluk
from modules.hospital.hms.repositories.base import BaseRepository


class TalukRepository(BaseRepository[Taluk]):
    model = Taluk

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    def _query(self):
        return select(Taluk).options(selectinload(Taluk.district))

    async def list_active(self) -> list[Taluk]:
        result = await self.session.execute(
            self._query().where(Taluk.is_active.is_(True)).order_by(Taluk.name, Taluk.code)
        )
        return list(result.scalars().all())

    async def get_by_code(self, code: str) -> Taluk | None:
        result = await self.session.execute(self._query().where(Taluk.code == code))
        return result.scalar_one_or_none()

    async def get_loaded(self, taluk_id: str) -> Taluk | None:
        result = await self.session.execute(self._query().where(Taluk.id == taluk_id))
        return result.scalar_one_or_none()
