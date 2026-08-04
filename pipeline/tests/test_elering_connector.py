from __future__ import annotations

import unittest

import pandas as pd

from pipeline.elering_connector import EleringConnector, _records_from_table


class EleringConnectorTests(unittest.TestCase):
    def test_discovers_public_workbook_links(self) -> None:
        html = """
        <a href="/files/liitumistaotlused-2026.xlsx">Liitumistaotlused, liitumispakkumused ja liitumislepingud</a>
        <a href="/files/tootmismoodulid.xlsx">Võrguga ühendatud tootmismoodulite andmed</a>
        <a href="/files/other.pdf">Other</a>
        """
        connector = EleringConnector(mode="official")

        links = connector._discover_workbook_links(html)

        self.assertEqual(len(links), 2)
        self.assertTrue(all(link[1].startswith("https://elering.ee/") for link in links))

    def test_parses_solar_rows_from_workbook_table(self) -> None:
        table = pd.DataFrame(
            [
                {
                    "Ärinimi": "Sopi Solar OÜ",
                    "Registrikood": "12345678",
                    "Tootmismooduli nimi": "Sopi päikesepark",
                    "Energiaallikas": "päikeseenergia",
                    "Liitumisvõimsus MW": "74,0",
                    "Liitumispunkt": "Sopi 110 kV",
                    "Maakond": "Pärnu maakond",
                    "Omavalitsus": "Põhja-Pärnumaa vald",
                },
                {
                    "Ärinimi": "Wind OÜ",
                    "Registrikood": "87654321",
                    "Tootmismooduli nimi": "Tuulepark",
                    "Energiaallikas": "tuul",
                    "Liitumisvõimsus MW": "20",
                    "Liitumispunkt": "Test",
                    "Maakond": "Pärnu maakond",
                    "Omavalitsus": "Põhja-Pärnumaa vald",
                },
            ]
        )

        records = _records_from_table(
            table,
            source_url="https://example.test/elering.xlsx",
            source_label="Võrguga ühendatud tootmismoodulite andmed_2025.xlsx",
            sheet_name="Sheet1",
            extracted_at="2026-04-26T00:00:00+00:00",
            is_mock=False,
            access_mode="official",
        )

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["company_name"], "Sopi Solar OÜ")
        self.assertEqual(records[0]["company_registry_code"], "12345678")
        self.assertEqual(records[0]["installed_capacity_mw"], 74.0)
        self.assertEqual(records[0]["status"], "active")


if __name__ == "__main__":
    unittest.main()
