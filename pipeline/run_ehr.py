from __future__ import annotations

import json

from pipeline.config import RAW_EXPORT_PATHS
from pipeline.ehr_connector import fetch_ehr


def main() -> None:
    frame = fetch_ehr()
    export_frame = frame.copy()
    export_frame["raw_payload"] = export_frame["raw_payload"].apply(lambda value: json.dumps(value, ensure_ascii=False))
    export_frame.to_csv(RAW_EXPORT_PATHS["ehr"], index=False)
    print(f"Wrote {len(frame)} EHR rows to {RAW_EXPORT_PATHS['ehr']}")


if __name__ == "__main__":
    main()
