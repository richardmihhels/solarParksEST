from __future__ import annotations

import unittest

from pipeline.confidence import compute_confidence


class ConfidenceTests(unittest.TestCase):
    def test_high_confidence_multisource_active_record(self) -> None:
        score = compute_confidence(
            {
                "latitude": 58.4021,
                "longitude": 24.6641,
                "source_links": [{"source_type": "elering"}, {"source_type": "ehr"}],
                "installed_capacity_mw": 32.5,
                "company_registry_code": "14990001",
                "source_elering_id": "ELR-001",
                "status": "active",
                "last_updated_date": "2026-02-18",
                "address": "Jaama tee 12 Sindi",
                "cadastral_unit": "73001:002:1450",
            }
        )
        self.assertGreaterEqual(score, 85)

    def test_sparse_record_scores_lower(self) -> None:
        score = compute_confidence(
            {
                "latitude": None,
                "longitude": None,
                "source_links": [{"source_type": "kotkas"}],
                "installed_capacity_mw": None,
                "estimated_capacity_mw": None,
                "company_registry_code": None,
                "source_elering_id": None,
                "status": "planned",
                "last_updated_date": "2021-01-01",
                "address": None,
                "cadastral_unit": None,
            }
        )
        self.assertLessEqual(score, 30)


if __name__ == "__main__":
    unittest.main()
