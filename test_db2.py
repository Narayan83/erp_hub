import asyncio
import sys
sys.path.insert(0, "E:/fullstack/others/erp_hub/apps/api")
sys.path.insert(0, "E:/fullstack/others/erp_hub/core")

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

from modules.hospital.hms.models.patient import Patient
from modules.hospital.hms.models.single_service_opd import SingleServiceOpdBill, SingleServiceOpdOption

DATABASE_URL = "postgresql+asyncpg://postgres:postpass@127.0.0.1:5432/erp_platform"


async def main():
    engine = create_async_engine(DATABASE_URL, echo=False)
    async with AsyncSession(engine) as session:
        # Count patients
        result = await session.execute(select(func.count()).select_from(Patient))
        patient_count = result.scalar_one()
        print(f"Total patients: {patient_count}")

        # Count bills
        result = await session.execute(select(func.count()).select_from(SingleServiceOpdBill))
        bill_count = result.scalar_one()
        print(f"Total SSO OPD bills: {bill_count}")

        # Count options
        result = await session.execute(select(func.count()).select_from(SingleServiceOpdOption))
        option_count = result.scalar_one()
        print(f"Total SSO OPD options: {option_count}")

        # Show some patients
        if patient_count > 0:
            result = await session.execute(select(Patient).limit(5))
            patients = list(result.scalars().all())
            for p in patients:
                print(f"  Patient: no={p.patient_no} name='{p.full_name}' active={p.is_active}")

        # Show some options
        if option_count > 0:
            result = await session.execute(select(SingleServiceOpdOption).limit(5))
            options = list(result.scalars().all())
            for o in options:
                print(f"  Option: id={o.id} name='{o.name}' menu_code='{o.menu_code}' use_patient_id={o.use_patient_id}")

    await engine.dispose()


asyncio.run(main())
