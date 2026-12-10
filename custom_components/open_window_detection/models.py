"""Data model shared by the framework-free core modules.

Nothing in this module imports homeassistant (NFR-1 of
docs/SPECIFICATION.md).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional


@dataclass(frozen=True)
class Sample:
    """One processed measurement point.

    ``ts`` is the unix timestamp in seconds (unique key, FR-5).
    ``humidity``, ``p_ml``/``ml_open`` and ``ref_open`` are optional.
    """

    ts: int
    indoor: float
    outdoor: float
    trm: float
    tcomf: float
    p_algo: float
    algo_open: Optional[bool] = None
    humidity: Optional[float] = None
    p_ml: Optional[float] = None
    ml_open: Optional[bool] = None
    ref_open: Optional[bool] = None

    def as_bool(self, value: Optional[bool]) -> Optional[bool]:
        """Normalise a stored 0/1/None column to bool/None."""
        if value is None:
            return None
        return bool(value)


@dataclass(frozen=True)
class MlModel:
    """A trained logistic regression model with its training metrics."""

    features: list
    means: list
    stds: list
    weights: list
    bias: float
    train_rows: int
    metrics: dict
    created: str = ""

    def with_created(self, created: str) -> "MlModel":
        return replace(self, created=created)
