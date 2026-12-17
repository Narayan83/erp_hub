from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    message: str = "ok"


class UserCreate(BaseModel):
    username: str | None = None
    email: str | None = None
    password: str
    full_name: str
    phone: str | None = None
    user_type_id: str | None = None
    is_active: bool = True
    # Optional role assignment at creation. When omitted, the endpoint keeps
    # the legacy behaviour (Super Admin grant if the product has no
    # role-mapping screen).
    role_ids: list[str] | None = None


class UserUpdate(BaseModel):
    username: str | None = None
    email: str | None = None
    password: str | None = None
    full_name: str | None = None
    phone: str | None = None
    user_type_id: str | None = None
    is_active: bool | None = None
    # When sent (even empty), replaces the user's role mappings.
    role_ids: list[str] | None = None


class UserOut(ORMModel):
    id: str
    username: str | None = None
    email: str
    full_name: str
    phone: str | None = None
    user_type_id: str | None = None
    user_type_name: str | None = None
    is_active: bool
    roles: list[str] = []
    role_ids: list[str] = []
    created_at: datetime | None = None
    updated_at: datetime | None = None


class UserTypeIn(BaseModel):
    code: str | None = None
    name: str
    sort_order: int = 0
    maps_to_doctor: bool = False
    is_active: bool = True


class UserTypeOut(ORMModel):
    id: str
    code: str
    name: str
    sort_order: int
    maps_to_doctor: bool = False
    is_active: bool


class RoleIn(BaseModel):
    role_name: str = Field(..., min_length=1, max_length=100)
    description: str | None = None
    is_active: bool = True


class RoleUpdate(BaseModel):
    role_name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    is_active: bool | None = None


class RoleOut(ORMModel):
    id: str
    role_name: str
    description: str | None = None
    is_active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class UserRoleMappingIn(BaseModel):
    user_id: str
    role_id: str
    priority: int = 1


class UserRoleMappingOut(ORMModel):
    id: str
    user_id: str
    role_id: str
    role_name: str | None = None
    priority: int


class RoleMenuPermissionItem(BaseModel):
    menu_id: str
    can_view: bool = True
    can_create: bool = False
    can_update: bool = False
    can_delete: bool = False


class RolePermissionsUpdate(BaseModel):
    permissions: list[RoleMenuPermissionItem] = []


class RoleMenuPermissionOut(RoleMenuPermissionItem):
    pass


class NotificationSetupItem(BaseModel):
    user_id: str
    is_enabled: bool = True


class NotificationSetupBulk(BaseModel):
    event_code: str = Field(..., min_length=1, max_length=80)
    recipients: list[NotificationSetupItem] = []
