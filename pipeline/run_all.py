from __future__ import annotations

from pipeline.merge_sources import build_and_write_outputs


def main() -> None:
    result = build_and_write_outputs()
    print(f"Wrote master dataset with {len(result.master_frame)} merged parks.")


if __name__ == "__main__":
    main()
