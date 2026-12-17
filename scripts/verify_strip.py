"""Verify stripped service codes."""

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
from sqlalchemy import select, func  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postpass@127.0.0.1:5432/erp_platform")


async def main() -> None:
    init_engine(DATABASE_URL, search_path_schemas=["hospital", "core", "public"])
    factory = get_session_factory()
    async with factory() as session:
        count = (await session.execute(select(func.count()).select_from(PatientServiceMaster))).scalar_one()
        print(f"Total services: {count}")

        print("\n--- OPD services ---")
        opds = (
            await session.execute(
                select(PatientServiceMaster)
                .where(PatientServiceMaster.code.like("OPD_%"))
                .order_by(PatientServiceMaster.code)
            )
        ).scalars().all()
        for s in opds:
            print(f"  {s.code:12s} | {s.name}")

        print("\n--- IPD services ---")
        ipds = (
            await session.execute(
                select(PatientServiceMaster)
                .where(PatientServiceMaster.code.like("IPD_%"))
                .order_by(PatientServiceMaster.code)
            )
        ).scalars().all()
        for s in ipds:
            print(f"  {s.code:12s} | {s.name}")


if __name__ == "__main__":
    asyncio.run(main())
