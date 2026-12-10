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
  FOREACH sch IN ARRAY ARRAY['public', 'hospital']
  LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = sch AND table_name = 'single_service_opd_options'
    ) THEN
      EXECUTE format(
        'ALTER TABLE %I.single_service_opd_options ADD COLUMN IF NOT EXISTS services_start_unselected BOOLEAN NOT NULL DEFAULT FALSE',
        sch
      );
    END IF;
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


async def ensure_hospital_columns(conn: AsyncConnection) -> None:
    await conn.execute(text(_SQL))
    await conn.execute(text(_GUARDIAN_SQL))
