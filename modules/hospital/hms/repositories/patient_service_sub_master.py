from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from modules.hospital.hms.models.patient_service_master import PatientServiceMaster
from modules.hospital.hms.models.patient_service_sub_master import PatientServiceSubMaster
from modules.hospital.hms.repositories.base import BaseRepository


class PatientServiceSubMasterRepository(BaseRepository[PatientServiceSubMaster]):
    model = PatientServiceSubMaster

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def list_all(
        self, *, service_id: str | None = None, active_only: bool = True
    ) -> list[PatientServiceSubMaster]:
        stmt = (
            select(PatientServiceSubMaster)
            .options(selectinload(PatientServiceSubMaster.service))
            .order_by(PatientServiceSubMaster.code)
        )
        if service_id:
            stmt = stmt.where(PatientServiceSubMaster.service_id == service_id)
        if active_only:
            stmt = stmt.where(PatientServiceSubMaster.is_active.is_(True))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, sub_id: str) -> PatientServiceSubMaster | None:
        result = await self.session.execute(
            select(PatientServiceSubMaster)
            .options(selectinload(PatientServiceSubMaster.service))
            .where(PatientServiceSubMaster.id == sub_id)
        )
        return result.scalar_one_or_none()

    async def get_by_code(self, service_id: str, code: str) -> PatientServiceSubMaster | None:
        result = await self.session.execute(
            select(PatientServiceSubMaster).where(
                PatientServiceSubMaster.service_id == service_id,
                PatientServiceSubMaster.code == code,
            )
        )
        return result.scalar_one_or_none()
