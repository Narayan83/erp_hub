"""Age text is stored as e.g. '17 Years', '8 Months', '20 Days'."""

import re

GUARDIAN_FIELDS = (
    "accompanied_by",
    "accompanied_aadhar",
    "accompanied_contact",
    "accompanied_relation",
)

_AGE = re.compile(r"^\s*(\d+)\s*(day|days|month|months|year|years)\s*$", re.IGNORECASE)


def guardian_applies(age: str | None) -> bool:
    """Under 18: any age in days or months, or a year value below 18."""
    if age is None:
        return False
    match = _AGE.match(str(age).strip())
    if not match:
        return False
    number = int(match.group(1))
    unit = match.group(2).lower()
    if unit.startswith("d") or unit.startswith("mo"):
        return True
    return number < 18


def apply_guardian_rule(payload: dict, *, current_age: str | None = None) -> None:
    """Keep accompanier details only when the age is under 18."""
    age = payload["age"] if "age" in payload else current_age
    if guardian_applies(age if isinstance(age, str) or age is None else str(age)):
        for key in GUARDIAN_FIELDS:
            if key not in payload or not isinstance(payload[key], str):
                continue
            payload[key] = payload[key].strip() or None
        return
    for key in GUARDIAN_FIELDS:
        payload[key] = None
