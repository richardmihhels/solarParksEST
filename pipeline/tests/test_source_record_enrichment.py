from __future__ import annotations

import unittest

import pandas as pd

from pipeline.source_record_enrichment import apply_source_records


MASTER_COLUMNS = [
    "id",
    "canonical_name",
    "alternative_names",
    "company_name",
    "company_registry_code",
    "status",
    "installed_capacity_mw",
    "estimated_capacity_mw",
    "county",
    "municipality",
    "settlement",
    "address",
    "cadastral_unit",
    "latitude",
    "longitude",
    "geometry",
    "source_elering_id",
    "source_kotkas_id",
    "source_ehr_id",
    "source_links",
    "first_seen_date",
    "last_updated_date",
    "confidence_score",
    "notes",
]


class SourceRecordEnrichmentTests(unittest.TestCase):
    def test_updates_existing_by_cadastral_unit(self) -> None:
        master = pd.DataFrame(
            [
                {
                    "id": "sopi",
                    "canonical_name": "Sopi Päikeseelektrijaam",
                    "alternative_names": [],
                    "company_name": None,
                    "company_registry_code": None,
                    "status": "planned",
                    "installed_capacity_mw": None,
                    "estimated_capacity_mw": None,
                    "county": "Pärnu maakond",
                    "municipality": "Põhja-Pärnumaa vald",
                    "settlement": None,
                    "address": "Sopi",
                    "cadastral_unit": "63801:001:0001",
                    "latitude": None,
                    "longitude": None,
                    "geometry": None,
                    "source_elering_id": None,
                    "source_kotkas_id": None,
                    "source_ehr_id": None,
                    "source_links": [],
                    "first_seen_date": "2026-01-01",
                    "last_updated_date": "2026-01-01",
                    "confidence_score": 0,
                    "notes": None,
                }
            ],
            columns=MASTER_COLUMNS,
        )
        source = pd.DataFrame(
            [
                {
                    "source_type": "renewable_auction",
                    "source_id": "auction-1",
                    "project_name": "Sopi Päikesepark",
                    "company_name": "Enefit Green AS",
                    "company_registry_code": "11184032",
                    "status": "permitted",
                    "estimated_capacity_mw": 74,
                    "county": "Pärnu maakond",
                    "municipality": "Põhja-Pärnumaa vald",
                    "cadastral_unit": "63801:001:0001",
                    "source_url": "https://example.test/auction",
                    "record_updated_at": "2026-02-01",
                    "raw_payload": {"row": 1},
                }
            ]
        )

        enriched = apply_source_records(master, source)

        self.assertEqual(len(enriched), 1)
        self.assertEqual(enriched.iloc[0]["company_name"], "Enefit Green AS")
        self.assertEqual(enriched.iloc[0]["company_registry_code"], "11184032")
        self.assertEqual(enriched.iloc[0]["estimated_capacity_mw"], 74)
        self.assertEqual(enriched.iloc[0]["status"], "permitted")
        self.assertEqual(enriched.iloc[0]["source_links"][0]["source_type"], "renewable_auction")

    def test_creates_new_large_source_backed_record(self) -> None:
        master = pd.DataFrame(columns=MASTER_COLUMNS)
        source = pd.DataFrame(
            [
                {
                    "source_type": "openstreetmap",
                    "source_id": "osm-way-1",
                    "project_name": "Large Solar Park",
                    "company_name": "Sample Solar OÜ",
                    "status": "active",
                    "installed_capacity_mw": 2.4,
                    "latitude": 58.1,
                    "longitude": 25.1,
                    "source_url": "https://www.openstreetmap.org/way/1",
                    "record_updated_at": "2026-02-01",
                    "raw_payload": {"id": 1},
                }
            ]
        )

        enriched = apply_source_records(master, source)

        self.assertEqual(len(enriched), 1)
        self.assertEqual(enriched.iloc[0]["canonical_name"], "Large Solar Park")
        self.assertEqual(enriched.iloc[0]["installed_capacity_mw"], 2.4)
        self.assertIn("POINT", enriched.iloc[0]["geometry"])


if __name__ == "__main__":
    unittest.main()
