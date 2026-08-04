from __future__ import annotations

from pathlib import Path

import pandas as pd

from pipeline.config import MANUAL_DATA_DIR, MOCK_DATA_DIR, get_geocoding_mode


class MaaAmetConnector:
    source_name = "maaamet"

    def __init__(self, mode: str | None = None) -> None:
        self.mode = (mode or get_geocoding_mode()).lower()

    def geocode(
        self,
        *,
        address: str | None = None,
        cadastral_unit: str | None = None,
        municipality: str | None = None,
    ) -> dict[str, object] | None:
        reference = self._load_reference()
        candidate = reference.copy()

        if cadastral_unit:
            match = candidate[candidate["cadastral_unit"].astype(str).str.casefold() == str(cadastral_unit).casefold()]
            if not match.empty:
                return match.iloc[0].to_dict()

        if address:
            match = candidate[candidate["address"].astype(str).str.casefold() == str(address).casefold()]
            if not match.empty:
                return match.iloc[0].to_dict()

        if municipality:
            match = candidate[candidate["municipality"].astype(str).str.casefold() == str(municipality).casefold()]
            if not match.empty:
                return match.iloc[0].to_dict()
        return None

    def _load_reference(self) -> pd.DataFrame:
        if self.mode == "mock":
            return pd.read_csv(MOCK_DATA_DIR / "maaamet_reference.csv")
        if self.mode == "manual":
            manual_path = MANUAL_DATA_DIR / "maaamet_reference.csv"
            if not manual_path.exists():
                raise FileNotFoundError(
                    f"Maa-amet reference file not found: {manual_path}. "
                    "Create it or switch GEOCODING_MODE=mock."
                )
            return pd.read_csv(manual_path)
        if self.mode == "official":
            raise NotImplementedError(
                "Official Maa- ja Ruumiamet API integration is not implemented in this MVP. "
                "Use manual or mock reference datasets and document the official endpoint before enabling it."
            )
        raise ValueError(f"Unsupported geocoding mode: {self.mode}")
