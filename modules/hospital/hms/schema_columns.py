"""Add hospital columns that create_all will not alter onto an existing database."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

_SQL = """
DO $$
DECLARE
  sch text;
  parties_schema text;
  missing bigint;
BEGIN
  FOR sch IN
    SELECT DISTINCT table_schema FROM information_schema.tables
    WHERE table_name = 'single_service_opd_options'
  LOOP
    EXECUTE format(
      'ALTER TABLE %I.single_service_opd_options ADD COLUMN IF NOT EXISTS services_start_unselected BOOLEAN NOT NULL DEFAULT FALSE',
      sch
    );
  END LOOP;

  SELECT table_schema INTO parties_schema
  FROM information_schema.tables
  WHERE table_name = 'parties' AND table_schema IN ('core', 'public')
  ORDER BY CASE table_schema WHEN 'core' THEN 0 ELSE 1 END
  LIMIT 1;

  IF parties_schema IS NULL THEN
    RETURN;
  END IF;

  FOREACH sch IN ARRAY ARRAY['public', 'hospital']
  LOOP
    IF NOT EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'patients'
    ) THEN
      CONTINUE;
    END IF;

    IF NOT EXISTS (
      SELECT 1 FROM information_schema.columns
      WHERE table_schema = sch AND table_name = 'patients' AND column_name = 'party_id'
    ) THEN
      EXECUTE format('ALTER TABLE %I.patients ADD COLUMN party_id UUID', sch);
    END IF;

    -- Patients may already hold a party_id that was never inserted into parties.
    -- Adding the foreign key then fails and the API never starts (bad gateway).
    -- Repair those rows by inserting a party that reuses the existing id.
    EXECUTE format(
      'SELECT count(*) FROM %I.patients pt WHERE pt.party_id IS NULL OR NOT EXISTS (SELECT 1 FROM %I.parties p WHERE p.id = pt.party_id)',
      sch, parties_schema
    ) INTO missing;

    IF missing > 0 THEN
      IF EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = sch
          AND t.relname = 'patients'
          AND c.conname = 'patients_party_id_fkey'
      ) THEN
        EXECUTE format(
          'ALTER TABLE %I.patients DROP CONSTRAINT patients_party_id_fkey',
          sch
        );
      END IF;

      EXECUTE format(
        'ALTER TABLE %I.patients ALTER COLUMN party_id DROP NOT NULL',
        sch
      );

      -- Prefer a customer party that already uses this patient number.
      EXECUTE format($sql$
        UPDATE %1$I.patients pt
        SET party_id = picked.party_id
        FROM (
          SELECT DISTINCT ON (p.id)
            pt.id AS patient_id,
            p.id AS party_id
          FROM %1$I.patients pt
          JOIN %2$I.parties p
            ON p.code = left(pt.patient_no, 40)
           AND p.party_type IN ('customer', 'both')
          WHERE (
              pt.party_id IS NULL
              OR NOT EXISTS (
                SELECT 1 FROM %2$I.parties existing WHERE existing.id = pt.party_id
              )
            )
            AND NOT EXISTS (
              SELECT 1 FROM %1$I.patients other
              WHERE other.id <> pt.id
                AND other.party_id = p.id
            )
          ORDER BY p.id, pt.patient_no
        ) picked
        WHERE pt.id = picked.patient_id
      $sql$, sch, parties_schema);

      EXECUTE format(
        'UPDATE %I.patients SET party_id = gen_random_uuid() WHERE party_id IS NULL',
        sch
      );

      EXECUTE format($sql$
        INSERT INTO %2$I.parties (
          id, party_type, code, name,
          address_line1, address_line2, address_line3, address_line4, pin_code,
          phone, mobile, email,
          opening_balance, opening_type, same_as_billing, is_active,
          created_at, updated_at
        )
        SELECT
          pt.party_id,
          'customer',
          CASE
            WHEN EXISTS (
              SELECT 1 FROM %2$I.parties p
              WHERE p.code = left(pt.patient_no, 40)
                AND p.party_type IN ('customer', 'both')
            )
            THEN 'P' || left(replace(pt.party_id::text, '-', ''), 31)
            ELSE left(pt.patient_no, 40)
          END,
          left(
            coalesce(
              nullif(btrim(concat_ws(' ', pt.first_name, pt.middle_name, pt.last_name)), ''),
              'Patient'
            ),
            200
          ),
          left(pt.contact_address1, 200),
          left(pt.contact_address2, 200),
          left(pt.contact_address3, 200),
          left(pt.contact_address4, 200),
          left(pt.contact_address5, 20),
          left(pt.phone, 30),
          left(pt.mobile, 30),
          left(pt.email, 255),
          0, 'Dr', true,
          coalesce(pt.is_active, true),
          NOW(), NOW()
        FROM %1$I.patients pt
        WHERE NOT EXISTS (
          SELECT 1 FROM %2$I.parties p WHERE p.id = pt.party_id
        )
      $sql$, sch, parties_schema);
    END IF;

    EXECUTE format(
      'CREATE UNIQUE INDEX IF NOT EXISTS ix_patients_party_id ON %I.patients (party_id)',
      sch
    );

    IF NOT EXISTS (
      SELECT 1
      FROM pg_constraint c
      JOIN pg_class t ON t.oid = c.conrelid
      JOIN pg_namespace n ON n.oid = t.relnamespace
      WHERE n.nspname = sch
        AND t.relname = 'patients'
        AND c.conname = 'patients_party_id_fkey'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.patients ADD CONSTRAINT patients_party_id_fkey FOREIGN KEY (party_id) REFERENCES %I.parties (id)',
        sch, parties_schema
      );
    END IF;

    EXECUTE format('SELECT count(*) FROM %I.patients WHERE party_id IS NULL', sch) INTO missing;
    IF missing = 0 THEN
      EXECUTE format('ALTER TABLE %I.patients ALTER COLUMN party_id SET NOT NULL', sch);
    END IF;
  END LOOP;
END $$;
"""


_GUARDIAN_SQL = """
DO $$
DECLARE
  sch text;
BEGIN
  FOREACH sch IN ARRAY ARRAY['public', 'hospital']
  LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'patients'
    ) THEN
      EXECUTE format('ALTER TABLE %I.patients ADD COLUMN IF NOT EXISTS accompanied_by VARCHAR(150)', sch);
      EXECUTE format('ALTER TABLE %I.patients ADD COLUMN IF NOT EXISTS accompanied_aadhar VARCHAR(20)', sch);
      EXECUTE format('ALTER TABLE %I.patients ADD COLUMN IF NOT EXISTS accompanied_contact VARCHAR(20)', sch);
      EXECUTE format('ALTER TABLE %I.patients ADD COLUMN IF NOT EXISTS accompanied_relation VARCHAR(80)', sch);
    END IF;
  END LOOP;
END $$;
"""


_PATHOLOGY_WALKIN_SQL = """
DO $$
DECLARE
  sch text;
BEGIN
  FOREACH sch IN ARRAY ARRAY['public', 'hospital']
  LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'hospital_profile'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.hospital_profile ADD COLUMN IF NOT EXISTS pathology_patient_id_required BOOLEAN NOT NULL DEFAULT TRUE',
        sch
      );
    END IF;

    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'pathology_bills'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.pathology_bills ADD COLUMN IF NOT EXISTS walk_in_name VARCHAR(200)',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.pathology_bills ALTER COLUMN patient_id DROP NOT NULL',
        sch
      );
    END IF;

    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'pathology_orders'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.pathology_orders ALTER COLUMN patient_id DROP NOT NULL',
        sch
      );
    END IF;
  END LOOP;
END $$;
"""


_PATIENT_DOCUMENT_SQL = """
DO $$
DECLARE
  sch text;
BEGIN
  FOREACH sch IN ARRAY ARRAY['public', 'hospital']
  LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'patient_documents'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.patient_documents ADD COLUMN IF NOT EXISTS source VARCHAR(10) NOT NULL DEFAULT ''SCAN''',
        sch
      );
      EXECUTE format('ALTER TABLE %I.patient_documents ADD COLUMN IF NOT EXISTS doctor_id UUID', sch);
      EXECUTE format('ALTER TABLE %I.patient_documents ADD COLUMN IF NOT EXISTS opd_bill_id UUID', sch);
      EXECUTE format(
        'ALTER TABLE %I.patient_documents ADD COLUMN IF NOT EXISTS single_service_bill_id UUID',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.patient_documents ADD COLUMN IF NOT EXISTS entered_by_user_id UUID',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.patient_documents ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.patient_documents ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()',
        sch
      );
    END IF;
  END LOOP;
END $$;
"""


_PHARMACY_PURCHASE_DISCOUNT_SQL = """
DO $$
DECLARE
  sch text;
BEGIN
  FOREACH sch IN ARRAY ARRAY['public', 'hospital']
  LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'pharmacy_purchase_bills'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_purchase_bills ADD COLUMN IF NOT EXISTS special_discount_amount NUMERIC(12, 2) NOT NULL DEFAULT 0',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_purchase_bills ADD COLUMN IF NOT EXISTS cash_discount_amount NUMERIC(12, 2) NOT NULL DEFAULT 0',
        sch
      );
    END IF;

    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'pharmacy_purchase_bill_lines'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_purchase_bill_lines ADD COLUMN IF NOT EXISTS special_discount_percent NUMERIC(6, 2) NOT NULL DEFAULT 0',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_purchase_bill_lines ADD COLUMN IF NOT EXISTS special_discount_amount NUMERIC(12, 2) NOT NULL DEFAULT 0',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_purchase_bill_lines ADD COLUMN IF NOT EXISTS cash_discount_percent NUMERIC(6, 2) NOT NULL DEFAULT 0',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_purchase_bill_lines ADD COLUMN IF NOT EXISTS cash_discount_amount NUMERIC(12, 2) NOT NULL DEFAULT 0',
        sch
      );
    END IF;
  END LOOP;
END $$;
"""


_PHARMACY_NEW_COLUMNS_SQL = """
DO $$
DECLARE
  sch text;
BEGIN
  FOREACH sch IN ARRAY ARRAY['public', 'hospital']
  LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'pharmacy_code_masters'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_code_masters ADD COLUMN IF NOT EXISTS address TEXT',
        sch
      );
    END IF;

    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'pharmacy_items'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_items ADD COLUMN IF NOT EXISTS factor NUMERIC(8, 2) DEFAULT 1',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_items DROP COLUMN IF EXISTS mrp',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_items ADD COLUMN IF NOT EXISTS company_id UUID',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_items ADD COLUMN IF NOT EXISTS hsn_code VARCHAR(20)',
        sch
      );
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_items ADD COLUMN IF NOT EXISTS tax_rate NUMERIC(6, 2)',
        sch
      );
    END IF;

    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'pharmacy_sale_bill_lines'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_sale_bill_lines ADD COLUMN IF NOT EXISTS mrp NUMERIC(12, 2) NOT NULL DEFAULT 0',
        sch
      );
      EXECUTE format('UPDATE %I.pharmacy_sale_bill_lines SET mrp = 0 WHERE mrp IS NULL', sch);
      EXECUTE format('ALTER TABLE %I.pharmacy_sale_bill_lines ALTER COLUMN mrp SET DEFAULT 0', sch);
      EXECUTE format('ALTER TABLE %I.pharmacy_sale_bill_lines ALTER COLUMN mrp SET NOT NULL', sch);
    END IF;

    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'pharmacy_purchase_bill_lines'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.pharmacy_purchase_bill_lines ADD COLUMN IF NOT EXISTS mrp NUMERIC(12, 2) NOT NULL DEFAULT 0',
        sch
      );
      EXECUTE format('UPDATE %I.pharmacy_purchase_bill_lines SET mrp = 0 WHERE mrp IS NULL', sch);
      EXECUTE format('ALTER TABLE %I.pharmacy_purchase_bill_lines ALTER COLUMN mrp SET DEFAULT 0', sch);
      EXECUTE format('ALTER TABLE %I.pharmacy_purchase_bill_lines ALTER COLUMN mrp SET NOT NULL', sch);
    END IF;
  END LOOP;
END $$;
"""


_SUB_SERVICE_SQL = """
DO $$
DECLARE
  sch text;
  has_services boolean;
  has_options boolean;
  has_bill_lines boolean;
BEGIN
  FOR sch IN
    SELECT DISTINCT table_schema FROM information_schema.tables
    WHERE table_name = 'patient_service_masters'
  LOOP
    SELECT EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'patient_service_sub_masters'
    ) INTO has_services;

    EXECUTE format($f$
      CREATE TABLE IF NOT EXISTS %I.patient_service_sub_masters (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        service_id UUID NOT NULL REFERENCES %I.patient_service_masters(id) ON DELETE CASCADE,
        code VARCHAR(30) NOT NULL,
        name VARCHAR(200) NOT NULL,
        rate NUMERIC(12, 2) NOT NULL DEFAULT 0,
        service_charge NUMERIC(12, 2) NOT NULL DEFAULT 0,
        close_date DATE,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_service_sub_code UNIQUE (service_id, code),
        CONSTRAINT uq_service_sub_name UNIQUE (service_id, name)
      )
    $f$, sch, sch);
    EXECUTE format(
      'CREATE INDEX IF NOT EXISTS ix_patient_service_sub_masters_service_id ON %I.patient_service_sub_masters (service_id)',
      sch
    );

    SELECT EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'single_service_opd_options'
    ) INTO has_options;

    IF has_options THEN
      EXECUTE format($f$
        CREATE TABLE IF NOT EXISTS %I.single_service_opd_option_sub_services (
          id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          option_id UUID NOT NULL REFERENCES %I.single_service_opd_options(id) ON DELETE CASCADE,
          sub_service_id UUID NOT NULL REFERENCES %I.patient_service_sub_masters(id),
          sort_order INTEGER NOT NULL DEFAULT 0,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          CONSTRAINT uq_sso_option_sub_service UNIQUE (option_id, sub_service_id)
        )
      $f$, sch, sch, sch);
      EXECUTE format(
        'CREATE INDEX IF NOT EXISTS ix_sso_option_sub_services_option_id ON %I.single_service_opd_option_sub_services (option_id)',
        sch
      );
      EXECUTE format(
        'CREATE INDEX IF NOT EXISTS ix_sso_option_sub_services_sub_service_id ON %I.single_service_opd_option_sub_services (sub_service_id)',
        sch
      );

      EXECUTE format(
        'ALTER TABLE %I.single_service_opd_options ADD COLUMN IF NOT EXISTS show_sub_services BOOLEAN NOT NULL DEFAULT FALSE',
        sch
      );
    END IF;

    SELECT EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'single_service_opd_bill_lines'
    ) INTO has_bill_lines;

    IF has_bill_lines THEN
      EXECUTE format(
        'ALTER TABLE %I.single_service_opd_bill_lines ADD COLUMN IF NOT EXISTS sub_service_id UUID',
        sch
      );
      IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_schema = sch AND constraint_name = 'fk_sso_bill_lines_sub_service'
      ) THEN
        EXECUTE format(
          'ALTER TABLE %I.single_service_opd_bill_lines ADD CONSTRAINT fk_sso_bill_lines_sub_service FOREIGN KEY (sub_service_id) REFERENCES %I.patient_service_sub_masters(id)',
          sch, sch
        );
      END IF;
    END IF;
  END LOOP;
END $$;
"""


_PATIENT_ID_AUTO_POPULATE_SQL = """
DO $$
DECLARE
  sch text;
BEGIN
  FOREACH sch IN ARRAY ARRAY['public', 'hospital']
  LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'hospital_profile'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.hospital_profile ADD COLUMN IF NOT EXISTS patient_id_auto_populate BOOLEAN NOT NULL DEFAULT TRUE',
        sch
      );
    END IF;
  END LOOP;
END $$;
"""

_PATIENT_NAME_OPTIONAL_SQL = """
DO $$
DECLARE
  sch text;
BEGIN
  FOREACH sch IN ARRAY ARRAY['public', 'hospital']
  LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'hospital_profile'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.hospital_profile ADD COLUMN IF NOT EXISTS patient_name_optional BOOLEAN NOT NULL DEFAULT FALSE',
        sch
      );
    END IF;

    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'patients'
    ) THEN
      EXECUTE format('ALTER TABLE %I.patients ALTER COLUMN first_name DROP NOT NULL', sch);
      EXECUTE format('ALTER TABLE %I.patients ALTER COLUMN gender DROP NOT NULL', sch);
    END IF;
  END LOOP;
END $$;
"""


async def ensure_hospital_columns(conn: AsyncConnection) -> None:
    await conn.execute(text(_SQL))
    await conn.execute(text(_GUARDIAN_SQL))
    await conn.execute(text(_PATHOLOGY_WALKIN_SQL))
    await conn.execute(text(_PATIENT_ID_AUTO_POPULATE_SQL))
    await conn.execute(text(_PATIENT_NAME_OPTIONAL_SQL))
    await conn.execute(text(_PATIENT_DOCUMENT_SQL))
    await conn.execute(text(_PHARMACY_PURCHASE_DISCOUNT_SQL))
    await conn.execute(text(_PHARMACY_NEW_COLUMNS_SQL))
    await conn.execute(text(_SUB_SERVICE_SQL))
