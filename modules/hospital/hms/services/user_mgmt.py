from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.repositories.doctor import DoctorRepository
from modules.hospital.hms.repositories.user import UserRepository
from modules.hospital.hms.repositories.user_type import UserTypeRepository
from modules.hospital.hms.schemas.user_mgmt import UserCreate, UserRead, UserUpdate


def doctor_already_mapped_message(label: str) -> str:
    return f"This doctor is already mapped to active user {label}"


class UserManagementService:
    def __init__(self, session: AsyncSession):
        self.repo = UserRepository(session)
        self.user_type_repo = UserTypeRepository(session)
        self.doctor_repo = DoctorRepository(session)

    def _to_read(self, user) -> UserRead:
        roles = [m.role.role_name for m in user.role_mappings if m.role]
        doctor_name = None
        if user.doctor:
            doctor_name = user.doctor.full_name
        return UserRead(
            id=user.id,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            user_type_id=user.user_type_id,
            user_type_code=user.user_type.code if user.user_type else None,
            user_type_name=user.user_type.name if user.user_type else None,
            maps_to_doctor=bool(user.user_type and user.user_type.maps_to_doctor),
            doctor_id=user.doctor_id,
            doctor_name=doctor_name,
            is_active=user.is_active,
            roles=roles,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    async def _validate_type_and_doctor(
        self,
        user_type_id: str,
        doctor_id: str | None,
    ) -> None:
        user_type = await self.user_type_repo.get_by_id(user_type_id)
        if not user_type or not user_type.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid user type")

        if user_type.maps_to_doctor:
            if not doctor_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Doctor is required for this user type",
                )
            doctor = await self.doctor_repo.get_by_id(doctor_id)
            if not doctor or not doctor.is_active:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid doctor")
        elif doctor_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Doctor can only be assigned to doctor user type",
            )

    async def _assert_doctor_free(self, doctor_id: str | None, *, exclude_user_id: str | None = None) -> None:
        if not doctor_id:
            return
        other = await self.repo.active_user_for_doctor(doctor_id, exclude_user_id=exclude_user_id)
        if other:
            label = other.username or other.email
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=doctor_already_mapped_message(label),
            )

    async def list_users(self, *, active_only: bool = True) -> list[UserRead]:
        users = await self.repo.list_users(active_only=active_only)
        return [self._to_read(u) for u in users]

    async def get_user(self, user_id: str) -> UserRead:
        user = await self.repo.get_with_roles(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return self._to_read(user)

    async def create_user(self, data: UserCreate) -> UserRead:
        data.email = data.email.strip().lower()
        if data.username is not None:
            data.username = data.username.strip() or None
        existing = await self.repo.get_by_email(data.email)
        if existing:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")
        if data.username:
            taken = await self.repo.get_by_username(data.username)
            if taken:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User ID already registered")
        await self._validate_type_and_doctor(data.user_type_id, data.doctor_id)
        await self._assert_doctor_free(data.doctor_id)
        user = await self.repo.create(data)
        return self._to_read(user)

    async def update_user(self, user_id: str, data: UserUpdate) -> UserRead:
        user = await self.repo.get_with_roles(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        if data.email and data.email.lower() != user.email:
            existing = await self.repo.get_by_email(data.email.lower())
            if existing:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already in use")

        user_type_id = data.user_type_id if data.user_type_id is not None else user.user_type_id
        if user_type_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User type is required")

        if "doctor_id" in data.model_dump(exclude_unset=True):
            doctor_id = data.doctor_id
        else:
            doctor_id = user.doctor_id

        await self._validate_type_and_doctor(user_type_id, doctor_id)
        await self._assert_doctor_free(doctor_id, exclude_user_id=user.id)
        if data.username is not None:
            username = data.username.strip() or None
            data.username = username
            if username:
                taken = await self.repo.get_by_username(username)
                if taken and taken.id != user.id:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User ID already registered")
        updated = await self.repo.update(user, data)
        return self._to_read(updated)

    async def delete_user(self, user_id: str) -> UserRead:
        user = await self.repo.get_with_roles(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        if user.email == "admin@admin.com":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete super admin user")
        deactivated = await self.repo.deactivate(user)
        return self._to_read(deactivated)
