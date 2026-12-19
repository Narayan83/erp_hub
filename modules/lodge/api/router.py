from fastapi import APIRouter

from modules.lodge.api.endpoints import cashbook as cashbook_endpoints
from modules.lodge.api.endpoints import financial_reports as financial_reports_endpoints
from modules.lodge.api.endpoints import lodge as lodge_endpoints

lodge_api = APIRouter()
module_api = lodge_api
MOUNT_PREFIX = "/lodge"

lodge_api.include_router(lodge_endpoints.router, tags=["lodge"])
lodge_api.include_router(
    financial_reports_endpoints.router, prefix="/financial-reports", tags=["lodge-reports"]
)
lodge_api.include_router(cashbook_endpoints.router, prefix="/cashbook", tags=["lodge-cashbook"])