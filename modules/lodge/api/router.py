from fastapi import APIRouter

from modules.lodge.api.endpoints import lodge as lodge_endpoints

lodge_api = APIRouter()
module_api = lodge_api
MOUNT_PREFIX = "/lodge"

lodge_api.include_router(lodge_endpoints.router, tags=["lodge"])