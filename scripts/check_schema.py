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
from sqlalchemy import text  # noqa: E402

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postpass@127.0.0.1:5432/erp_platform")


async def main() -> None:
    init_engine(DATABASE_URL)
    factory = get_session_factory()
    async with factory() as session:
        r = await session.execute(
            text(
                "SELECT table_schema, table_name FROM information_schema.tables "
                "WHERE table_name IN ('departments','patient_service_masters') "
                "ORDER BY table_schema, table_name"
            )
        )
        for row in r:
            print(row)


if __name__ == "__main__":
    asyncio.run(main())
