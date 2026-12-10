from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from modules.hospital.hms.models.patient_registration import PatientRegistration
from modules.hospital.hms.repositories.base import BaseRepository


class PatientRegistrationRepository(BaseRepository[PatientRegistration]):
    model = PatientRegistration

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    def _query(self):
        return select(PatientRegistration).options(
            selectinload(PatientRegistration.patient),
            selectinload(PatientRegistration.doctor),
        )

    async def list_between(self, date_from: date, date_to: date) -> list[PatientRegistration]:
        result = await self.session.execute(
            self._query()
            .where(PatientRegistration.is_active.is_(True))
            .where(PatientRegistration.registration_date >= date_from)
            .where(PatientRegistration.registration_date <= date_to)
            .order_by(PatientRegistration.created_at.desc())
            .limit(1000)
        )
        return list(result.scalars().all())

    async def get_loaded(self, registration_id: str) -> PatientRegistration | None:
        result = await self.session.execute(
            self._query().where(PatientRegistration.id == registration_id)
        )
        return result.scalar_one_or_none()
