from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(slots=True)
class PipelineResult:
    raw_frames: dict[str, pd.DataFrame]
    normalized_frame: pd.DataFrame
    master_frame: pd.DataFrame
