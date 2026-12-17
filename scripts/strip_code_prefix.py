"""Strip the first 3 characters (SS_ / BL_) from service codes."""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv()

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)
sys.path.insert(0, os.path.join(_PROJECT_ROOT, "apps", "api"))
sys.path.insert(0, os.path.join(_PROJECT_ROOT, "core"))

from erp_core.database import init_engine, get_session_factory  # noqa: E402
from modules.hospital.hms.models.patient_service_master import (  # noqa: E402
    PatientServiceMaster,
)
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postpass@127.0.0.1:5432/erp_platform")


async def main() -> None:
    init_engine(DATABASE_URL, search_path_schemas=["hospital", "core", "public"])
    factory = get_session_factory()
    async with factory() as session:
        result = await session.execute(
            select(PatientServiceMaster).where(
                PatientServiceMaster.code.like("SS_%") | PatientServiceMaster.code.like("BL_%")
            )
        )
        services = result.scalars().all()

        updated = 0
        skipped = 0
        for s in services:
            new_code = s.code[3:]  # strip first 3 chars
            if new_code == s.code:
                skipped += 1
                continue
            # check for collision
            existing = (
                await session.execute(
                    select(PatientServiceMaster).where(PatientServiceMaster.code == new_code)
                )
            ).scalar_one_or_none()
            if existing:
                print(f"COLLISION: {s.code} -> {new_code} already exists as {existing.code}")
                skipped += 1
                continue
            s.code = new_code
            updated += 1

        await session.commit()
        print(f"Updated codes: {updated}, skipped: {skipped}")


if __name__ == "__main__":
    asyncio.run(main())
