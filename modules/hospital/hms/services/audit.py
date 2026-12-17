"""Write audit trail rows (same transaction as the change they record)."""

from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.models.auth import User
from modules.hospital.hms.models.audit_log import HmsAuditLog

MENU_LABELS = {
    "medicine_sale_bill": "Medicine Sale Bill",
    "medicine_sales_return": "Medicine Sales Return",
    "medicine_purchase_bill_109": "Medicine Purchase Bill",
    "medicine_purchase_return": "Medicine Purchase Return",
    "sales_register": "Sales Register",
    "purchase_register": "Purchase Register",
    "sales_return_register": "Sales Return Register",
    "purchase_return_register": "Purchase Return Register",
}


def menu_label(menu_code: str | None) -> str | None:
    if not menu_code:
        return None
    return MENU_LABELS.get(menu_code) or menu_code.replace("_", " ").title()


async def record_audit(
    session: AsyncSession,
    *,
    user: User | None,
    action: str,
    menu_code: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    ref_no: str | None = None,
    summary: str | None = None,
    details: dict | None = None,
) -> None:
    code = (menu_code or "").strip().lower() or None
    session.add(
        HmsAuditLog(
            user_id=user.id if user else None,
            user_name=((user.full_name if user else None) or (user.username if user else None)),
            user_email=user.email if user else None,
            menu_code=code,
            menu_label=menu_label(code),
            action=action.upper(),
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None,
            ref_no=(str(ref_no)[:120] if ref_no else None),
            summary=(summary[:2000] if summary else None),
            details=details,
        )
    )
