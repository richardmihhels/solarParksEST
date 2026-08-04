from __future__ import annotations

import json

from pipeline.config import RAW_EXPORT_PATHS
from pipeline.kotkas_connector import fetch_kotkas


def main() -> None:
    frame = fetch_kotkas()
    export_frame = frame.copy()
    export_frame["raw_payload"] = export_frame["raw_payload"].apply(lambda value: json.dumps(value, ensure_ascii=False))
    export_frame.to_csv(RAW_EXPORT_PATHS["kotkas"], index=False)
    print(f"Wrote {len(frame)} KOTKAS rows to {RAW_EXPORT_PATHS['kotkas']}")


if __name__ == "__main__":
    main()
