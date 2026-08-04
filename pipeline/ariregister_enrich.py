"""Match solar parks to likely owner companies via Äriregister open data.

Produces `pipeline/data/ariregister_owner_candidates.csv` for human review.
Does not mutate the master CSV — matches are noisy and need triage.

Match tiers (highest precision first):
  1. address_exact       — company `ads_normaliseeritud_taisaadress` == park address
  2. address_cadastral   — company address contains park cadastral unit
  3. name_token_county   — solar/energy-named company contains park key token
                           AND is registered in the same county
  4. name_token_any      — same as above without county constraint (lower confidence)

Run:
  python -m pipeline.ariregister_enrich \
      --ariregister /tmp/ettevotja_rekvisiidid__lihtandmed.csv \
      --master pipeline/solar_parks_master.csv \
      --output pipeline/data/ariregister_owner_candidates.csv
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd


SOLAR_NAME_PATTERN = re.compile(
    r"päike|paike|solar|elektrijaam|päikesepark|elektritoot|energ",
    re.IGNORECASE,
)

# Tokens stripped from park names to leave the "key" identifying token.
PARK_NAME_NOISE = {
    "päikeseelektrijaam",
    "päikeseelektrijaama",
    "päikesepark",
    "päikesejaam",
    "päikese",
    "paikeseelektrijaam",
    "elektrijaam",
    "elektritootmisrajatis",
    "elektritootmise",
    "elektripaigaldis",
    "salvestusseadmed",
    "salvestusseade",
    "elektrienergia",
    "pej",
    "pv",
    "etapp",
    "i",
    "ii",
    "iii",
    "iv",
    "v",
    "1",
    "2",
    "3",
    "kw",
    "mw",
}

COMPANY_SUFFIX_NOISE = {
    "oü",
    "ou",
    "as",
    "uü",
    "uu",
    "tü",
    "tu",
    "fie",
    "mtü",
    "sa",
    "päikeseelektrijaam",
    "päikesepark",
    "päikesejaam",
    "päike",
    "solar",
    "energia",
    "energy",
    "elektrijaam",
    "elektrijaamad",
    "pargid",
    "park",
    "pej",
    "pv",
    "estonia",
    "eesti",
}


def _normalize(text: str | None) -> str:
    if not isinstance(text, str):
        return ""
    return text.strip().casefold()


def _tokens(text: str | None, stoplist: set[str]) -> list[str]:
    if not isinstance(text, str):
        return []
    parts = re.split(r"[\s,./\-_+&]+", text.casefold())
    return [p for p in parts if p and p not in stoplist and not p.isdigit()]


def _park_key_token(name: str | None) -> str | None:
    toks = _tokens(name, PARK_NAME_NOISE)
    return toks[0] if toks else None


def _company_key_tokens(name: str | None) -> set[str]:
    return set(_tokens(name, COMPANY_SUFFIX_NOISE))


def load_ariregister(path: Path) -> pd.DataFrame:
    df = pd.read_csv(
        path,
        sep=";",
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )
    df["_name_norm"] = df["nimi"].map(_normalize)
    df["_addr_norm"] = df["ads_normaliseeritud_taisaadress"].map(_normalize)
    df["_addr_free_norm"] = df["ettevotja_aadress"].map(_normalize)
    df["_status"] = df["ettevotja_staatus"]
    # Only consider currently registered (R) entities — drops liquidated etc.
    df = df[df["_status"] == "R"].copy()
    return df


def build_indexes(ari: pd.DataFrame) -> dict:
    address_index: dict[str, list[int]] = defaultdict(list)
    for idx, addr in ari["_addr_norm"].items():
        if addr:
            address_index[addr].append(idx)

    solar_mask = ari["_name_norm"].str.contains(SOLAR_NAME_PATTERN, na=False)
    solar_companies = ari[solar_mask].copy()
    solar_companies["_key_tokens"] = solar_companies["nimi"].map(_company_key_tokens)

    token_index: dict[str, list[int]] = defaultdict(list)
    for idx, toks in solar_companies["_key_tokens"].items():
        for token in toks:
            if len(token) < 3:
                continue
            token_index[token].append(idx)

    # County token (first word of registered EHAK text, e.g. "Harju maakond")
    solar_companies["_county"] = (
        solar_companies["asukoha_ehak_tekstina"]
        .fillna("")
        .str.extract(r"([A-Za-zÕÄÖÜõäöü\-]+ maakond)", expand=False)
        .fillna("")
        .str.casefold()
    )

    return {
        "address_index": address_index,
        "token_index": token_index,
        "solar_companies": solar_companies,
        "ari": ari,
    }


def _company_row(ari: pd.DataFrame, idx: int) -> dict:
    row = ari.loc[idx]
    return {
        "company_name": row["nimi"],
        "company_registry_code": row["ariregistri_kood"],
        "company_address": row["ads_normaliseeritud_taisaadress"] or row["ettevotja_aadress"],
        "company_url": row["teabesysteemi_link"],
    }


def match_park(park: pd.Series, idx: dict) -> list[dict]:
    candidates: list[dict] = []
    park_addr = _normalize(park.get("address"))
    park_county = _normalize(park.get("county"))
    cadastral = _normalize(park.get("cadastral_unit"))

    # Tier 1: exact ADS address match
    if park_addr and park_addr in idx["address_index"]:
        for company_idx in idx["address_index"][park_addr]:
            row = _company_row(idx["ari"], company_idx)
            row.update({"match_method": "address_exact", "confidence": 90})
            candidates.append(row)

    # Tier 2: cadastral unit appears in free-form address
    if cadastral:
        ari = idx["ari"]
        cad_hits = ari.index[ari["_addr_free_norm"].str.contains(re.escape(cadastral), na=False)]
        for company_idx in cad_hits:
            row = _company_row(ari, company_idx)
            row.update({"match_method": "address_cadastral", "confidence": 80})
            candidates.append(row)

    # Tier 3 & 4: name-token match against solar-named companies
    park_token = _park_key_token(park.get("canonical_name"))
    if park_token and len(park_token) >= 3:
        company_idxs = idx["token_index"].get(park_token, [])
        solar = idx["solar_companies"]
        for company_idx in company_idxs:
            row = _company_row(idx["ari"], company_idx)
            company_county = solar.at[company_idx, "_county"]
            same_county = bool(park_county) and company_county == park_county
            row.update(
                {
                    "match_method": "name_token_county" if same_county else "name_token_any",
                    "confidence": 70 if same_county else 45,
                }
            )
            candidates.append(row)

    # De-dup: keep highest confidence per registry code
    best: dict[str, dict] = {}
    for cand in candidates:
        code = cand["company_registry_code"]
        if code not in best or cand["confidence"] > best[code]["confidence"]:
            best[code] = cand
    return sorted(best.values(), key=lambda c: -c["confidence"])


def enrich(master_path: Path, ariregister_path: Path, output_path: Path) -> pd.DataFrame:
    master = pd.read_csv(master_path)
    ari = load_ariregister(ariregister_path)
    idx = build_indexes(ari)

    rows = []
    for _, park in master.iterrows():
        if isinstance(park.get("company_name"), str) and park["company_name"].strip():
            continue
        for cand in match_park(park, idx):
            rows.append(
                {
                    "park_id": park["id"],
                    "park_name": park["canonical_name"],
                    "park_address": park.get("address"),
                    "park_county": park.get("county"),
                    "park_cadastral_unit": park.get("cadastral_unit"),
                    **cand,
                }
            )

    output = pd.DataFrame(rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(output_path, index=False)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ariregister", type=Path, required=True)
    parser.add_argument("--master", type=Path, default=Path("pipeline/solar_parks_master.csv"))
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("pipeline/data/ariregister_owner_candidates.csv"),
    )
    args = parser.parse_args()

    output = enrich(args.master, args.ariregister, args.output)
    parks_with_candidate = output["park_id"].nunique() if not output.empty else 0
    by_method = output["match_method"].value_counts().to_dict() if not output.empty else {}
    print(f"Wrote {len(output)} candidate rows for {parks_with_candidate} parks → {args.output}")
    for method, count in by_method.items():
        print(f"  {method}: {count}")


if __name__ == "__main__":
    main()
