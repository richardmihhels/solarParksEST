from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from pipeline.owner_enrichment import apply_owner_enrichment


class OwnerEnrichmentTests(unittest.TestCase):
    def test_applies_only_unique_high_confidence_match(self) -> None:
        master = pd.DataFrame(
            [
                {
                    "id": "safe",
                    "company_name": None,
                    "company_registry_code": None,
                    "source_links": [],
                    "latitude": 59.0,
                    "longitude": 24.0,
                    "installed_capacity_mw": None,
                    "estimated_capacity_mw": None,
                    "address": "A",
                    "cadastral_unit": "1",
                    "last_updated_date": "2026-01-01",
                    "source_elering_id": None,
                    "status": "active",
                    "confidence_score": 0,
                },
                {
                    "id": "ambiguous",
                    "company_name": None,
                    "company_registry_code": None,
                    "source_links": [],
                    "confidence_score": 0,
                },
            ]
        )
        candidates = pd.DataFrame(
            [
                {
                    "park_id": "safe",
                    "company_name": "Safe OÜ",
                    "company_registry_code": "123",
                    "company_url": "https://example.test/123",
                    "company_address": "A",
                    "match_method": "address_exact",
                    "confidence": 90,
                },
                {
                    "park_id": "ambiguous",
                    "company_name": "Left OÜ",
                    "company_registry_code": "456",
                    "company_url": "https://example.test/456",
                    "company_address": "B",
                    "match_method": "address_exact",
                    "confidence": 90,
                },
                {
                    "park_id": "ambiguous",
                    "company_name": "Right OÜ",
                    "company_registry_code": "789",
                    "company_url": "https://example.test/789",
                    "company_address": "B",
                    "match_method": "address_exact",
                    "confidence": 90,
                },
            ]
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidates.csv"
            candidates.to_csv(path, index=False)
            enriched = apply_owner_enrichment(master, path, min_confidence=90)

        self.assertEqual(enriched.loc[0, "company_name"], "Safe OÜ")
        self.assertEqual(enriched.loc[0, "company_registry_code"], "123")
        self.assertEqual(enriched.loc[0, "source_links"][0]["source_type"], "ariregister")
        self.assertIsNone(enriched.loc[1, "company_name"])


if __name__ == "__main__":
    unittest.main()
