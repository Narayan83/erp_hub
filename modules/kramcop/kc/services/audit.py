from uuid import UUID

from sqlalchemy import String, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.kramcop.kc.models.auth import User
from modules.kramcop.kc.models.masters import AuditLog


async def write_audit(
    session: AsyncSession,
    user: User | None,
    action: str,
    entity: str,
    entity_id: str = "",
    detail: str = "",
) -> None:
    session.add(
        AuditLog(
            user_id=str(user.id) if user and user.id else "",
            username=(user.username if user else "") or "",
            action=action,
            entity=entity,
            entity_id=str(entity_id or ""),
            detail=detail[:2000],
        )
    )


async def list_audit(
    session: AsyncSession,
    page: int = 1,
    page_size: int = 10,
    *,
    filters: dict[str, str] | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
):
    columns = {
        "created_at": cast(AuditLog.created_at, String),
        "username": AuditLog.username,
        "action": AuditLog.action,
        "entity": AuditLog.entity,
        "entity_id": AuditLog.entity_id,
        "detail": AuditLog.detail,
    }
    conditions = [
        columns[key].ilike(f"%{value.strip()}%")
        for key, value in (filters or {}).items()
        if key in columns and value.strip()
    ]
    count_stmt = select(func.count(AuditLog.id))
    stmt = select(AuditLog)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        stmt = stmt.where(*conditions)
    total = int((await session.execute(count_stmt)).scalar() or 0)
    sort_column = columns.get(sort_by, columns["created_at"])
    order_column = sort_column.desc() if sort_dir.lower() == "desc" else sort_column.asc()
    rows = (
        await session.execute(
            stmt.order_by(order_column, AuditLog.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return rows, total
