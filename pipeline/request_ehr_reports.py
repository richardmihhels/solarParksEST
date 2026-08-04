from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from pipeline.config import EHR_REQUESTS_DIR, ensure_pipeline_directories, get_ehr_report_email
from pipeline.ehr_public import (
    EHR_ACTIVE_STATUS_CODE,
    EHR_POWER_TKOOD,
    EHR_SOLAR_USAGE_CODE,
    build_public_report_requests,
    submit_public_report_request,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Prepare or submit lawful public EHR avaandmed report requests for Estonian solar parks."
        )
    )
    parser.add_argument(
        "--email",
        default=get_ehr_report_email(),
        help="Notification email for EHR public report generation. Defaults to EHR_REPORT_EMAIL.",
    )
    parser.add_argument(
        "--county",
        action="append",
        dest="counties",
        help="Optional county filter. Repeat for multiple counties. Accepts EHAK code or full county name.",
    )
    parser.add_argument(
        "--include-non-active",
        action="store_true",
        help="Request all solar structures, not only active/OLEMA records.",
    )
    parser.add_argument(
        "--submit",
        action="store_true",
        help="Submit the requests to the public EHR API instead of printing dry-run payloads.",
    )
    return parser


def _write_response(payload: dict[str, str], response: dict[str, object]) -> Path:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    county = payload.get("county", "all")
    report_code = payload["report_code"]
    output_path = EHR_REQUESTS_DIR / f"{timestamp}_{report_code}_{county}.json"
    output_path.write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    ensure_pipeline_directories()
    requests_to_make = build_public_report_requests(
        args.email or "",
        county_filters=args.counties,
        active_only=not args.include_non_active,
    )

    if not args.submit:
        print("Prepared EHR public report requests:")
        print(json.dumps(requests_to_make, ensure_ascii=False, indent=2))
        print("")
        print("Notes:")
        print(f"- Solar usage filter (`kaos`) is fixed to {EHR_SOLAR_USAGE_CODE}.")
        print(f"- Capacity requests use technical code (`tkood`) {EHR_POWER_TKOOD}.")
        if not args.include_non_active:
            print(f"- Status filter (`seisund`) is fixed to {EHR_ACTIVE_STATUS_CODE}.")
        print("- Save emailed CSV exports under `pipeline/data/manual/ehr/` and rerun with `EHR_SOURCE_MODE=manual`.")
        return

    if not args.email:
        parser.error("--email or EHR_REPORT_EMAIL is required when --submit is used.")

    print(f"Submitting {len(requests_to_make)} EHR request(s)...")
    for payload in requests_to_make:
        response = submit_public_report_request(payload)
        output_path = _write_response(payload, response)
        print(f"- Submitted {payload['report_code']} ({payload.get('county', 'all')}) -> {output_path}")

    print("Next step: wait for the public EHR export email, download the CSV files, place them under `pipeline/data/manual/ehr/`, and rerun `python -m pipeline.run_all` with `EHR_SOURCE_MODE=manual`.")


if __name__ == "__main__":
    main()
