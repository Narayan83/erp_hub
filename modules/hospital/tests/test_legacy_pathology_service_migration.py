import asyncio
import unittest

from modules.hospital.hms.services.legacy_migration import (
    DEFAULT_MAPPINGS,
    _ensure_lab_service_group,
    _migrate_pathology_services,
)


class _Result:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value


class _Session:
    def __init__(self, results=None):
        self.executions = []
        self.results = iter(results or ["lab-group-id"])

    async def execute(self, statement, params=None):
        self.executions.append((str(statement), params))
        return _Result(next(self.results, "lab-group-id"))


class PathologyServiceMigrationTests(unittest.TestCase):
    def test_lab_group_lookup_uses_canonical_code_not_name(self):
        session = _Session([None, None, "canonical-lab-group-id"])

        group_id = asyncio.run(_ensure_lab_service_group(session))

        self.assertEqual(group_id, "canonical-lab-group-id")
        self.assertIn("WHERE code = 'LAB'", session.executions[0][0])
        self.assertNotIn("name", session.executions[0][0].lower())
        self.assertIn("INSERT INTO service_groups", session.executions[1][0])

    def test_imports_code_name_and_rate_into_lab_service(self):
        session = _Session()
        result = asyncio.run(
            _migrate_pathology_services(
                session,
                [
                    {"CD": 42, "CNAME": "Complete Blood Count", "RATE": "125.50"},
                    {"CD": None, "CNAME": "Invalid service", "RATE": "0"},
                ],
            )
        )

        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["source_rows"], 2)
        _, payload = session.executions[1]
        self.assertEqual(payload["code"], "P42")
        self.assertEqual(payload["name"], "Complete Blood Count")
        self.assertEqual(payload["rate"], 125.5)
        self.assertEqual(payload["group_id"], "lab-group-id")

    def test_catalog_uses_null_mrk_filter_and_defaults_to_selected(self):
        mapping = next(
            row for row in DEFAULT_MAPPINGS if row["key"] == "pathology_services"
        )

        self.assertEqual(mapping["legacy_table"], "pservice")
        self.assertEqual(mapping["source_filter"], "MRK IS NULL")
        self.assertTrue(mapping["default_selected"])


if __name__ == "__main__":
    unittest.main()
