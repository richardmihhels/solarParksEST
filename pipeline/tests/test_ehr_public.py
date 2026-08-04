from __future__ import annotations

import unittest

import pandas as pd

from pipeline.ehr_connector import EhrConnector
from pipeline.ehr_public import (
    EHR_ACTIVE_STATUS_CODE,
    EHR_POWER_TKOOD,
    EHR_SOLAR_USAGE_CODE,
    build_public_report_requests,
    normalize_county_codes,
)


class EhrPublicTests(unittest.TestCase):
    def test_normalize_county_codes(self) -> None:
        self.assertEqual(normalize_county_codes(["79"]), ["79"])
        self.assertEqual(normalize_county_codes(["Tartu maakond"]), ["79"])

    def test_build_public_report_requests(self) -> None:
        requests = build_public_report_requests("analyst@example.com", county_filters=["79"])
        self.assertEqual(len(requests), 3)
        self.assertEqual({request["county"] for request in requests}, {"79"})
        self.assertEqual({request["kaos"] for request in requests}, {EHR_SOLAR_USAGE_CODE})
        self.assertEqual({request["seisund"] for request in requests}, {EHR_ACTIVE_STATUS_CODE})

        technical = [request for request in requests if request["report_code"] == "eh_tehna"]
        self.assertEqual(len(technical), 1)
        self.assertEqual(technical[0]["tkood"], EHR_POWER_TKOOD)

    def test_extract_nested_power_technical_rows(self) -> None:
        connector = EhrConnector(mode="mock")
        payload = {
            "ehitis": {
                "ehitiseKehand": {
                    "kehand": [
                        {
                            "ehitiseOsad": {
                                "ehitiseOsa": [
                                    {
                                        "ehitiseOsaTehnilisedNaitajad": {
                                            "tehnilineNaitaja": [
                                                {
                                                    "tenaId": EHR_POWER_TKOOD,
                                                    "nimetus": "Võimsus (kW)",
                                                    "lisavaartus": "20.0",
                                                }
                                            ]
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }
            }
        }

        rows = connector._extract_technical_rows(payload)
        self.assertEqual(connector._extract_capacity_from_technical(rows), 0.02)

    def test_manual_technical_lookup_filters_to_power_rows(self) -> None:
        connector = EhrConnector(mode="mock")
        frame = pd.DataFrame(
            [
                {"ehit_id": "1", "tkood": EHR_POWER_TKOOD, "nimetus": "Võimsus (kW)", "lisavaartus": "500"},
                {"ehit_id": "1", "tkood": "999", "nimetus": "Kõrgus (m)", "lisavaartus": "9999"},
            ]
        )

        result = connector._technical_lookup(frame)
        self.assertEqual(result.iloc[0]["installed_capacity_mw"], 0.5)


if __name__ == "__main__":
    unittest.main()
