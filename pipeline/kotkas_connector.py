from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from pipeline.config import MANUAL_DATA_DIR, MOCK_DATA_DIR, get_connector_mode


class KotkasConnector:
    source_name = "kotkas"

    def __init__(self, mode: str | None = None) -> None:
        self.mode = (mode or get_connector_mode(self.source_name)).lower()

    def fetch(self) -> pd.DataFrame:
        if self.mode == "mock":
            return self._load_mock()
        if self.mode == "manual":
            return self._load_manual()
        if self.mode == "official":
            raise NotImplementedError(
                "Official KOTKAS crawling is intentionally not implemented in this MVP. "
                "Use manual CSV imports that respect access controls and public terms."
            )
        raise ValueError(f"Unsupported KOTKAS mode: {self.mode}")

    def _load_mock(self) -> pd.DataFrame:
        return self._load_csv(MOCK_DATA_DIR / "kotkas_permits.csv", is_mock=True)

    def _load_manual(self) -> pd.DataFrame:
        return self._load_csv(MANUAL_DATA_DIR / "kotkas_manual.csv", is_mock=False)

    def _load_csv(self, path: Path, *, is_mock: bool) -> pd.DataFrame:
        if not path.exists():
            raise FileNotFoundError(
                f"KOTKAS input file not found: {path}. "
                "Create the manual import file or use SOURCE_UPDATE_MODE=mock."
            )
        frame = pd.read_csv(path)
        extracted_at = datetime.now(timezone.utc).isoformat()
        frame["source"] = self.source_name
        frame["installed_capacity_mw"] = None
        frame["status_raw"] = frame["proceeding_status"]
        frame["phase_raw"] = frame["project_phase"]
        frame["connection_point"] = None
        frame["commissioning_date"] = None
        frame["record_updated_at"] = frame["decision_date"]
        frame["access_mode"] = self.mode
        frame["is_mock"] = is_mock
        frame["extracted_at"] = extracted_at
        frame["raw_payload"] = frame.apply(lambda row: row.to_dict(), axis=1)
        return frame


def fetch_kotkas(mode: str | None = None) -> pd.DataFrame:
    return KotkasConnector(mode=mode).fetch()
