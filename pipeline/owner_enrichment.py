from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from pipeline.confidence import compute_confidence
from pipeline.config import get_owner_enrichment_min_confidence


REQUIRED_COLUMNS = {
    "park_id",
    "company_name",
    "company_registry_code",
    "company_url",
    "match_method",
    "confidence",
}


def _valid_text(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def _safe_owner_matches(candidates: pd.DataFrame, *, min_confidence: int) -> dict[str, dict[str, Any]]:
    if candidates.empty or not REQUIRED_COLUMNS.issubset(candidates.columns):
        return {}

    candidates = candidates.copy()
    candidates["confidence"] = pd.to_numeric(candidates["confidence"], errors="coerce")
    candidates = candidates[candidates["confidence"] >= min_confidence]
    candidates = candidates.dropna(subset=["park_id", "company_name", "company_registry_code"])
    if candidates.empty:
        return {}

    matches: dict[str, dict[str, Any]] = {}
    for park_id, group in candidates.groupby("park_id", dropna=True):
        top_confidence = group["confidence"].max()
        top = group[group["confidence"] == top_confidence]
        if len(top) != 1:
            continue
        row = top.iloc[0].to_dict()
        matches[str(park_id)] = row
    return matches


def apply_owner_enrichment(
    master_frame: pd.DataFrame,
    candidates_path: Path,
    *,
    min_confidence: int | None = None,
) -> pd.DataFrame:
    if master_frame.empty or not candidates_path.exists():
        return master_frame

    min_confidence = min_confidence if min_confidence is not None else get_owner_enrichment_min_confidence()
    candidates = pd.read_csv(candidates_path)
    matches = _safe_owner_matches(candidates, min_confidence=min_confidence)
    if not matches:
        return master_frame

    enriched = master_frame.copy()
    today = date.today().isoformat()
    for index, park in enriched.iterrows():
        if _valid_text(park.get("company_registry_code")):
            continue
        match = matches.get(str(park.get("id")))
        if not match:
            continue

        enriched.at[index, "company_name"] = _valid_text(match.get("company_name"))
        enriched.at[index, "company_registry_code"] = _valid_text(match.get("company_registry_code"))

        source_links = park.get("source_links") or []
        source_links = list(source_links) if isinstance(source_links, list) else []
        source_links.append(
            {
                "source_type": "ariregister",
                "source_id": _valid_text(match.get("company_registry_code")),
                "source_url": _valid_text(match.get("company_url")),
                "document_url": None,
                "last_seen_date": today,
                "raw_table": "ariregister_owner_candidates",
                "raw_payload": {
                    "company_name": _valid_text(match.get("company_name")),
                    "company_registry_code": _valid_text(match.get("company_registry_code")),
                    "company_address": _valid_text(match.get("company_address")),
                    "match_method": _valid_text(match.get("match_method")),
                    "confidence": int(match.get("confidence")),
                },
                "is_mock": False,
            }
        )
        enriched.at[index, "source_links"] = source_links
        enriched.at[index, "confidence_score"] = compute_confidence(enriched.loc[index].to_dict())

    return enriched
