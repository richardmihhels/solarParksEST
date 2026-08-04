from __future__ import annotations

import unittest

import pandas as pd

from pipeline.ametlikud_teadaanded_enrich import parse_notice_text
from pipeline.osm_enrich import parse_overpass_json
from pipeline.public_source_utils import parse_power_mw
from pipeline.renewable_auction_enrich import parse_auction_table


class PublicSourceExtractorTests(unittest.TestCase):
    def test_parse_power_mw_with_units(self) -> None:
        self.assertEqual(parse_power_mw("1,5 MW"), 1.5)
        self.assertEqual(parse_power_mw("1500 kW"), 1.5)

    def test_parse_notice_text_extracts_company_capacity_and_cadastre(self) -> None:
        record = parse_notice_text(
            "KSH algatamata jätmine. Sample Solar OÜ kavandab 12 MW päikeseparki "
            "katastriüksusel 12345:123:1234.",
            "https://example.test/notice",
            "notice-1",
        )

        self.assertIsNotNone(record)
        assert record is not None
        self.assertEqual(record["company_name"], "Sample Solar OÜ")
        self.assertEqual(record["estimated_capacity_mw"], 12)
        self.assertEqual(record["cadastral_unit"], "12345:123:1234")

    def test_parse_auction_table_extracts_solar_rows(self) -> None:
        table = pd.DataFrame(
            [
                {
                    "Pakkuja": "Auction Solar OÜ",
                    "Registrikood": "12345678",
                    "Projekt": "Auction päikesepark",
                    "Maht MW": "5 MW",
                    "Asukoht": "Test vald",
                }
            ]
        )

        frame = parse_auction_table(table, "https://example.test/auction")

        self.assertEqual(len(frame), 1)
        self.assertEqual(frame.iloc[0]["company_name"], "Auction Solar OÜ")
        self.assertEqual(frame.iloc[0]["estimated_capacity_mw"], 5)

    def test_parse_overpass_json_extracts_operator_and_capacity(self) -> None:
        records = parse_overpass_json(
            {
                "elements": [
                    {
                        "type": "way",
                        "id": 42,
                        "center": {"lat": 58.0, "lon": 25.0},
                        "tags": {
                            "power": "plant",
                            "plant:source": "solar",
                            "name": "OSM Solar Park",
                            "operator": "Operator OÜ",
                            "plant:output:electricity": "3 MW",
                        },
                    }
                ]
            }
        )

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["company_name"], "Operator OÜ")
        self.assertEqual(records[0]["installed_capacity_mw"], 3)
        self.assertEqual(records[0]["latitude"], 58.0)


if __name__ == "__main__":
    unittest.main()
