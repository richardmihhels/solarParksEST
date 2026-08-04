from __future__ import annotations

import unittest

import pandas as pd

from pipeline.deduplicate import dedupe_match_score, deduplicate_frame, should_merge


class DeduplicateTests(unittest.TestCase):
    def test_matching_records_merge_into_single_cluster(self) -> None:
        frame = pd.DataFrame(
            [
                {
                    "source": "elering",
                    "source_id": "ELR-001",
                    "raw_name": "Sample Sindi Solar Park",
                    "project_name": "Sample Sindi Solar Park",
                    "name_key": "sample sindi solar park",
                    "company_name": "Sample Sun OÜ",
                    "company_key": "sample sun ou",
                    "company_registry_code": "14990001",
                    "status": "active",
                    "installed_capacity_mw": 32.5,
                    "estimated_capacity_mw": 32.5,
                    "county": "Pärnu maakond",
                    "municipality": "Pärnu linn",
                    "settlement": "Sindi",
                    "address": "Jaama tee 12 Sindi",
                    "address_key": "jaama tee 12 sindi",
                    "cadastral_unit": "73001:002:1450",
                    "latitude": 58.4021,
                    "longitude": 24.6641,
                    "record_updated_at": "2024-03-14",
                    "source_url": "https://example.test/elr-001",
                    "document_url": None,
                    "raw_payload": {},
                    "is_mock": True,
                },
                {
                    "source": "ehr",
                    "source_id": "EHR-001",
                    "raw_name": "Sindi Päikesepark",
                    "project_name": "Sindi Solar Park",
                    "name_key": "sindi solar park",
                    "company_name": "Sample Sun OÜ",
                    "company_key": "sample sun ou",
                    "company_registry_code": "14990001",
                    "status": "active",
                    "installed_capacity_mw": 32.5,
                    "estimated_capacity_mw": 32.5,
                    "county": "Pärnu maakond",
                    "municipality": "Pärnu linn",
                    "settlement": "Sindi",
                    "address": "Jaama tee 12 Sindi",
                    "address_key": "jaama tee 12 sindi",
                    "cadastral_unit": "73001:002:1450",
                    "latitude": 58.4020,
                    "longitude": 24.6640,
                    "record_updated_at": "2024-02-27",
                    "source_url": "https://example.test/ehr-001",
                    "document_url": None,
                    "raw_payload": {},
                    "is_mock": True,
                },
            ]
        )

        merged = deduplicate_frame(frame)
        self.assertEqual(len(merged), 1)
        self.assertGreaterEqual(dedupe_match_score(frame.iloc[0].to_dict(), frame.iloc[1].to_dict()), 52)

    def test_different_records_do_not_merge(self) -> None:
        left = {
            "name_key": "sample sindi solar park",
            "company_key": "sample sun ou",
            "company_registry_code": "14990001",
            "municipality": "Pärnu linn",
            "county": "Pärnu maakond",
            "address_key": "jaama tee 12 sindi",
            "cadastral_unit": "73001:002:1450",
            "latitude": 58.4021,
            "longitude": 24.6641,
            "installed_capacity_mw": 32.5,
            "estimated_capacity_mw": 32.5,
            "raw_name": "Sample Sindi Solar Park",
        }
        right = {
            "name_key": "sample viljandi agro solar",
            "company_key": "agrovolt viljandi ou",
            "company_registry_code": "16997731",
            "municipality": "Põhja-Sakala vald",
            "county": "Viljandi maakond",
            "address_key": "pargi tn 2 suure-jaani",
            "cadastral_unit": "75902:001:0215",
            "latitude": 58.5388,
            "longitude": 25.4691,
            "installed_capacity_mw": None,
            "estimated_capacity_mw": 9.5,
            "raw_name": "Sample Viljandi Agro Solar",
        }
        self.assertLess(dedupe_match_score(left, right), 52)

    def test_same_source_records_do_not_merge_by_similarity_alone(self) -> None:
        left = {
            "source": "ehr",
            "source_id": "221341273",
            "name_key": "paikeseelektrijaam",
            "company_key": None,
            "company_registry_code": None,
            "municipality": "Lääne-Harju vald",
            "county": "Harju maakond",
            "address_key": "perbi vanatoa",
            "cadastral_unit": "43101:001:9999",
            "latitude": 59.201,
            "longitude": 23.811,
            "installed_capacity_mw": None,
            "estimated_capacity_mw": None,
            "raw_name": "Päikeseelektrijaam",
        }
        right = {
            "source": "ehr",
            "source_id": "221348522",
            "name_key": "paikeseelektrijaam",
            "company_key": None,
            "company_registry_code": None,
            "municipality": "Saue vald",
            "county": "Harju maakond",
            "address_key": "aedevahe",
            "cadastral_unit": "72701:004:1234",
            "latitude": 59.266,
            "longitude": 24.482,
            "installed_capacity_mw": None,
            "estimated_capacity_mw": None,
            "raw_name": "Päikeseelektrijaam",
        }
        self.assertFalse(should_merge(left, right))


if __name__ == "__main__":
    unittest.main()
