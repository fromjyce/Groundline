"""Config loading (disk side effects live in io/)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from groundline.core.schemas import DifficultyVector

REPO = Path(__file__).resolve().parents[3]


def load_yaml(path: str | Path) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text())
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a mapping")
    return data


def load_bins(path: str | Path = REPO / "configs" / "families" / "pid.yaml") -> dict[int, DifficultyVector]:
    raw = load_yaml(path)["bins"]
    return {int(k): DifficultyVector.model_validate(v) for k, v in sorted(raw.items())}
