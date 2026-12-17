"""Ingest OPD/IPD/Department master data into the hospital database."""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv()

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)  # project root for `modules` package
sys.path.insert(0, os.path.join(_PROJECT_ROOT, "apps", "api"))
sys.path.insert(0, os.path.join(_PROJECT_ROOT, "core"))

from erp_core.database import init_engine, get_session_factory  # noqa: E402
from modules.hospital.hms.models.department import Department  # noqa: E402
from modules.hospital.hms.models.patient_service_master import (  # noqa: E402
    PatientServiceMaster,
)
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postpass@127.0.0.1:5432/erp_platform")

DEPARTMENTS = [
    (1, "GYNOCOLOGY"),
    (2, "MEDICINE"),
    (3, "PDIATRIC"),
    (4, "ORTHOPEDIC"),
    (5, "SURGERY"),
    (6, "OPHTHO"),
    (7, "ENT"),
    (8, "UROLOGY"),
    (9, "E C G"),
    (10, "MEDICINE M.D."),
    (11, "AYURVEDIC"),
    (12, "DR. SHASHANK"),
    (13, "IMPLANTS"),
    (14, "AUTOCLAV"),
    (15, "DR. NITIN PIKLE"),
    (16, "FLUOROSCOPY"),
    (17, "WATER BED"),
    (18, "ECHO"),
    (19, "TMT"),
    (28, "ORTO P G"),
]

OPD_SERVICES = [
    (0, "SS_OPD_0", "NONE"),
    (1, "SS_OPD_1", "CONSULTATION"),
    (2, "SS_OPD_2", "USG"),
    (3, "SS_OPD_3", "PROCEDURE"),
    (4, "SS_OPD_4", "AMBULANCE  KA 30 8631"),
    (5, "SS_OPD_5", "IPD MEDICINE"),
    (6, "SS_OPD_6", "MLC"),
    (7, "SS_OPD_7", "INDOOR ADVANCE"),
    (8, "SS_OPD_8", "INDOOR CHARGES"),
    (9, "SS_OPD_9", "MTP"),
    (10, "SS_OPD_10", "X-RAY  AMOUNT"),
    (11, "SS_OPD_11", "LAB AMOUNT"),
    (12, "SS_OPD_12", "E C G"),
    (13, "SS_OPD_13", "CERTIFICATE"),
    (14, "SS_OPD_14", "OPD  MEDICINE"),
    (15, "SS_OPD_15", "OXYGEN"),
    (16, "SS_OPD_16", "IMPLANTS"),
    (17, "SS_OPD_17", "AUTOCLAVE"),
    (18, "SS_OPD_18", "OPERATION CHARGES"),
    (19, "SS_OPD_19", "BLOOD BANK"),
    (20, "SS_OPD_20", "RBS STRIP"),
    (21, "SS_OPD_21", "Dressing"),
    (22, "SS_OPD_22", "Pricking Charge"),
    (23, "SS_OPD_23", "Nebulization"),
    (24, "SS_OPD_24", "ECHO"),
    (25, "SS_OPD_25", "SWARNA BINDU"),
    (26, "SS_OPD_26", "OTHER"),
    (27, "SS_OPD_27", "VENTILATOR  TUBING"),
    (28, "SS_OPD_28", "VENTILATOR FILTER"),
    (30, "SS_OPD_30", "TAB"),
    (31, "SS_OPD_31", "NOT TAKEN"),
    (32, "SS_OPD_32", "PENTAVAC"),
    (33, "SS_OPD_33", "INJ"),
    (34, "SS_OPD_34", "COPPET-T"),
    (35, "SS_OPD_35", "USG WITH COPPER-T"),
    (36, "SS_OPD_36", "EMILY"),
    (37, "SS_OPD_37", "CONSULTATION ANC"),
    (38, "SS_OPD_38", "USG WITH ANC"),
    (39, "SS_OPD_39", "03-11-2026"),
]

IPD_SERVICES = [
    (1, "BL_IPD_1", "ADMISSION"),
    (2, "BL_IPD_2", "ROOM RENT"),
    (3, "BL_IPD_3", "NURSING CARE"),
    (4, "BL_IPD_4", "NIL"),
    (5, "BL_IPD_5", "DELIVERY CHARGE"),
    (6, "BL_IPD_6", "ANAESTHESIA"),
    (7, "BL_IPD_7", "OPERATION CHARGE LSCS"),
    (8, "BL_IPD_8", "O.T CHARGE"),
    (9, "BL_IPD_9", "O.T ASSISTANCE CHARGE"),
    (10, "BL_IPD_10", "ASST.SURGEON CHARGE"),
    (11, "BL_IPD_11", "DRUGS"),
    (12, "BL_IPD_12", "IMMUNISATION"),
    (13, "BL_IPD_13", "PHOTOTHERAPHY"),
    (14, "BL_IPD_14", "PAEDIATRIC"),
    (15, "BL_IPD_15", "OPERATION-PERINAL ABSCESS"),
    (16, "BL_IPD_16", "WOUND CLEANING+DRESSING"),
    (18, "BL_IPD_18", "LAPAROSCOPIC PROCEDURE"),
    (19, "BL_IPD_19", "NURSING CARE"),
    (20, "BL_IPD_20", "L.T.CHARGE"),
    (21, "BL_IPD_21", "U.S.G"),
    (22, "BL_IPD_22", "INCUBATOR CARE"),
    (23, "BL_IPD_23", "CONSULTATION"),
    (24, "BL_IPD_24", "OUTLET FORCEPS"),
    (25, "BL_IPD_25", "INJ.ANTI-D"),
    (26, "BL_IPD_26", "WARMER"),
    (27, "BL_IPD_27", "VISITING CHARGE"),
    (28, "BL_IPD_28", "FORCEPS"),
    (29, "BL_IPD_29", "BLOOD SUGAR"),
    (30, "BL_IPD_30", "INJ.C-PINK"),
    (31, "BL_IPD_31", "INJ.TOPAC"),
    (32, "BL_IPD_32", "TAPE"),
    (34, "BL_IPD_34", "DRESSING"),
    (35, "BL_IPD_35", "I AND D"),
    (36, "BL_IPD_36", "EVACUATION"),
    (37, "BL_IPD_37", "ABORTION"),
    (38, "BL_IPD_38", "D AND C"),
    (39, "BL_IPD_39", "BLOOD TRASFER"),
    (40, "BL_IPD_40", "INJ.OROFER"),
    (41, "BL_IPD_41", "INJ. LUPRODEX"),
    (42, "BL_IPD_42", "GARDASIL"),
    (43, "BL_IPD_43", "EMERGENCY"),
    (44, "BL_IPD_44", "HAEMOTOMA DRAINAGE"),
    (45, "BL_IPD_45", "SUTURING"),
    (46, "BL_IPD_46", "P C"),
    (47, "BL_IPD_47", "DILATATION"),
    (48, "BL_IPD_48", "SURGEON CHARGES"),
    (49, "BL_IPD_49", "EMILY"),
    (50, "BL_IPD_50", "INJ.HCG"),
    (51, "BL_IPD_51", "MTP"),
    (52, "BL_IPD_52", "CERVARIX"),
    (53, "BL_IPD_53", "BREAST PUMP"),
    (54, "BL_IPD_54", "PHYSICIAN CHARGES"),
    (55, "BL_IPD_55", "INJ. OROFER FCM"),
    (56, "BL_IPD_56", "PPH"),
    (57, "BL_IPD_57", "DUE AMOUNT"),
    (58, "BL_IPD_58", "MRD"),
    (59, "BL_IPD_59", "NEBILISATION"),
    (60, "BL_IPD_60", "TUBECTOMY"),
    (61, "BL_IPD_61", "SUTURING"),
    (62, "BL_IPD_62", "HERNIYA MESH"),
    (63, "BL_IPD_63", ""),
    (64, "BL_IPD_64", ""),
    (65, "BL_IPD_65", "DR. DWIJARAJ VISIT"),
    (66, "BL_IPD_66", "DR. DWIJARAJ VISIT"),
    (67, "BL_IPD_67", "ANTIBIOTICS"),
    (68, "BL_IPD_68", "PROCEDURE"),
    (69, "BL_IPD_69", "SPECIALIST"),
    (70, "BL_IPD_70", "ICU"),
    (71, "BL_IPD_71", "VICRYL & OTHER"),
    (72, "BL_IPD_72", "EVACATION"),
    (73, "BL_IPD_73", "DR. VIJAY KUMAR"),
    (74, "BL_IPD_74", "SURGEON CHARGE"),
    (75, "BL_IPD_75", "DISPOSIBLES"),
    (76, "BL_IPD_76", "INJ. TAZOMUST"),
    (77, "BL_IPD_77", "BIOPSY"),
    (78, "BL_IPD_78", "MEDICAL MANAGEMENT"),
    (79, "BL_IPD_79", "INJ. ATOSIBAN"),
    (80, "BL_IPD_80", "INTENSIVIST-DR AJEY HEGDE"),
    (81, "BL_IPD_81", "NST/CTG"),
    (82, "BL_IPD_82", "CRITICAL CARE"),
    (83, "BL_IPD_83", "CERVICAL STITCH"),
    (84, "BL_IPD_84", "INJ-BOOSTRIX"),
    (85, "BL_IPD_85", "ANAPHYLAXIS"),
    (86, "BL_IPD_86", "RE-STITCH"),
]


async def ingest(session: AsyncSession) -> None:
    from decimal import Decimal

    # Departments
    dept_created = 0
    dept_skipped = 0
    for sort_order, name in DEPARTMENTS:
        existing = (
            await session.execute(select(Department).where(Department.name == name.strip()))
        ).scalar_one_or_none()
        if existing:
            dept_skipped += 1
            continue
        code = f"DEPT{sort_order:03d}"
        item = Department(code=code, name=name.strip(), sort_order=sort_order, is_active=True)
        session.add(item)
        dept_created += 1

    await session.flush()

    # Patient services (OPD + IPD)
    svc_created = 0
    svc_skipped = 0
    svc_errors = 0

    for sort_order, code, name in OPD_SERVICES + IPD_SERVICES:
        name = (name or "").strip()
        if not name:
            svc_errors += 1
            print(f"SKIP (empty name): {code}")
            continue
        existing = (
            await session.execute(
                select(PatientServiceMaster).where(PatientServiceMaster.code == code)
            )
        ).scalar_one_or_none()
        if existing:
            svc_skipped += 1
            continue
        item = PatientServiceMaster(
            code=code,
            name=name,
            rate=Decimal("0"),
            service_charge=Decimal("0"),
            is_active=True,
        )
        session.add(item)
        svc_created += 1

    await session.flush()

    print(f"Departments: created={dept_created}, skipped={dept_skipped}")
    print(f"Services: created={svc_created}, skipped={svc_skipped}, errors={svc_errors}")


async def main() -> None:
    init_engine(DATABASE_URL, search_path_schemas=["hospital", "core", "public"])
    factory = get_session_factory()
    async with factory() as session:
        await ingest(session)
        await session.commit()


if __name__ == "__main__":
    asyncio.run(main())
