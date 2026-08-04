from __future__ import annotations

import json

from pipeline.config import RAW_EXPORT_PATHS
from pipeline.elering_connector import fetch_elering


def main() -> None:
    frame = fetch_elering()
    export_frame = frame.copy()
    export_frame["raw_payload"] = export_frame["raw_payload"].apply(lambda value: json.dumps(value, ensure_ascii=False))
    export_frame.to_csv(RAW_EXPORT_PATHS["elering"], index=False)
    print(f"Wrote {len(frame)} Elering rows to {RAW_EXPORT_PATHS['elering']}")


if __name__ == "__main__":
    main()
