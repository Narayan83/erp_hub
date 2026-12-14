from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.api.deps import get_current_user, get_session
from modules.hospital.hms.models.user import User
from modules.hospital.hms.schemas.doctor_desk import DoctorDeskRead
from modules.hospital.hms.services.doctor_desk import DoctorDeskService

router = APIRouter()


@router.get("/patients", response_model=DoctorDeskRead)
async def list_doctor_desk_patients(
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    token_session: str | None = Query(None, pattern="^(morning|evening)$"),
    doctor_id: str | None = Query(None),
    q: str | None = Query(None, max_length=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await DoctorDeskService(session).list_patients(
        user=current_user,
        date_from=date_from,
        date_to=date_to,
        token_session=token_session,
        doctor_id=doctor_id,
        query=q,
    )
