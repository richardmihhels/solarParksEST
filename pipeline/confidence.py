from __future__ import annotations

from datetime import date, datetime


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value)).date()
    except ValueError:
        try:
            return date.fromisoformat(str(value))
        except ValueError:
            return None


def compute_confidence(record: dict[str, object]) -> int:
    score = 5

    if record.get("latitude") is not None and record.get("longitude") is not None:
        score += 20

    source_links = record.get("source_links") or []
    source_count = len(source_links)
    if source_count >= 3:
        score += 25
    elif source_count == 2:
        score += 18
    elif source_count == 1:
        score += 8

    if record.get("installed_capacity_mw") is not None:
        score += 12
    elif record.get("estimated_capacity_mw") is not None:
        score += 8

    if record.get("company_registry_code"):
        score += 10

    if record.get("source_elering_id") and record.get("status") == "active":
        score += 15

    last_updated = _parse_date(record.get("last_updated_date"))
    if last_updated:
        age_days = (date.today() - last_updated).days
        if age_days <= 365:
            score += 10
        elif age_days <= 730:
            score += 5

    if record.get("address") and record.get("cadastral_unit"):
        score += 15
    elif record.get("address") or record.get("cadastral_unit"):
        score += 8

    return max(0, min(100, int(score)))
