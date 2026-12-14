"""Shared doctor-login rule used by tokens, patient documents, and doctor desk.

Doctor user types are always scoped to current_user.doctor_id. A doctor login
that has no linked profile is rejected with one message so callers do not
invent their own copy of the check.
"""

from fastapi import HTTPException, status

from modules.hospital.hms.models.user import User

DOCTOR_NOT_LINKED = "Doctor login is not linked to a doctor profile"


def is_doctor_login(user: User) -> bool:
    return bool(user.user_type and user.user_type.maps_to_doctor)


def linked_doctor_id(user: User) -> str | None:
    """Doctor id for a doctor login, or None when the login is not a doctor.

    Raises 400 when the user type maps to a doctor but doctor_id is empty.
    """
    if not is_doctor_login(user):
        return None
    if not user.doctor_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=DOCTOR_NOT_LINKED,
        )
    return user.doctor_id
