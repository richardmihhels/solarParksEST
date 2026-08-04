from __future__ import annotations

import unittest

from pipeline.normalize_names import normalize_company_name, normalize_park_name, normalize_status


class NormalizeNamesTests(unittest.TestCase):
    def test_company_name_normalization(self) -> None:
        self.assertEqual(normalize_company_name("Sample Sun OU"), "Sample Sun OÜ")

    def test_park_name_normalization(self) -> None:
        self.assertEqual(normalize_park_name("Sindi Päikesepark"), "Sindi Solar Park")

    def test_status_mapping(self) -> None:
        self.assertEqual(normalize_status("ehr", "building_permit_issued", "building_permit_issued"), "permitted")
        self.assertEqual(normalize_status("elering", "active", "active"), "active")
        self.assertEqual(normalize_status("ehr", "EHITIS_SEISUND_OLEMA", None), "active")
        self.assertEqual(normalize_status("ehr", "EHITIS_SEISUND_PYSTI", None), "under_construction")
        self.assertEqual(normalize_status("ehr", "EHITIS_SEISUND_KAVAN", None), "planned")


if __name__ == "__main__":
    unittest.main()
