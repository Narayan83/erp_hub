"""Core notification setup, shared by every product (see roles.py)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.api.deps import get_current_user, get_session
from erp_core.models.auth import NotificationSetup, User
from erp_core.schemas.user_mgmt import NotificationSetupBulk

router = APIRouter()


@router.get("/setup")
async def get_notification_setup(
    event_code: str = Query(...),
    _u: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    rows = (
        await session.execute(
            select(NotificationSetup).where(NotificationSetup.event_code == event_code)
        )
    ).scalars().all()
    enabled_ids = {row.user_id for row in rows if row.is_enabled}
    users = (
        await session.execute(
            select(User).where(User.is_active.is_(True)).order_by(User.full_name)
        )
    ).scalars().all()
    return {
        "event_code": event_code,
        "users": [
            {
                "user_id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "is_enabled": u.id in enabled_ids,
            }
            for u in users
        ],
    }


@router.put("/setup")
async def save_notification_setup(
    data: NotificationSetupBulk,
    _u: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await session.execute(
        delete(NotificationSetup).where(NotificationSetup.event_code == data.event_code)
    )
    count = 0
    for item in data.recipients:
        if not item.is_enabled:
            continue
        session.add(
            NotificationSetup(
                event_code=data.event_code,
                user_id=item.user_id,
                is_enabled=True,
            )
        )
        count += 1
    await session.flush()
    return {"event_code": data.event_code, "recipient_count": count}
