from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from pipeline.public_major_parks import apply_public_major_parks


class PublicMajorParksTests(unittest.TestCase):
    def test_updates_matching_public_major_park(self) -> None:
        master = pd.DataFrame(
            [
                {
                    "id": "sopi",
                    "canonical_name": "Sopi Päikeseelektrijaam",
                    "company_name": None,
                    "company_registry_code": None,
                    "installed_capacity_mw": None,
                    "estimated_capacity_mw": None,
                    "county": "Pärnu maakond",
                    "municipality": "Põhja-Pärnumaa vald",
                    "address": "Pärnu maakond, Põhja-Pärnumaa vald, Metsaküla, Sopi",
                    "source_links": [],
                    "latitude": 58.0,
                    "longitude": 24.0,
                    "last_updated_date": "2026-01-01",
                    "source_elering_id": None,
                    "status": "active",
                    "confidence_score": 0,
                }
            ]
        )
        public = pd.DataFrame(
            [
                {
                    "park_name": "Sopi Päikeseelektrijaam",
                    "company_name": "Enefit Green AS",
                    "company_registry_code": "",
                    "status": "active",
                    "installed_capacity_mw": 74,
                    "estimated_capacity_mw": 74,
                    "county": "Pärnu maakond",
                    "municipality": "Põhja-Pärnumaa vald",
                    "address_match": "Sopi",
                    "source_url": "https://example.test/sopi",
                    "source_name": "Example",
                    "notes": "Public source",
                }
            ]
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "public.csv"
            public.to_csv(path, index=False)
            enriched = apply_public_major_parks(master, path)

        self.assertEqual(enriched.iloc[0]["company_name"], "Enefit Green AS")
        self.assertEqual(enriched.iloc[0]["installed_capacity_mw"], 74)
        self.assertEqual(enriched.iloc[0]["source_links"][0]["source_type"], "public_major_park")


if __name__ == "__main__":
    unittest.main()
