"""Comparison of a predictor against the measured window sensor (FR-2).

Computes confusion counts and derived metrics from stored samples.
Only samples that carry a measurement (``ref_open`` not null) are
counted (FR-2 AC2.2). Framework-free: standard library only (NFR-1).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from .models import Sample


@dataclass(frozen=True)
class Confusion:
    """Confusion counts of a predictor against the measurement."""

    tp: int = 0
    fp: int = 0
    tn: int = 0
    fn: int = 0

    @property
    def total(self) -> int:
        return self.tp + self.fp + self.tn + self.fn

    def as_dict(self) -> dict:
        return {"tp": self.tp, "fp": self.fp,
                "tn": self.tn, "fn": self.fn}


@dataclass(frozen=True)
class Metrics:
    """Agreement metrics (FR-2 AC2.1)."""

    accuracy: Optional[float]
    precision: Optional[float]
    recall: Optional[float]
    f1: Optional[float]
    samples: int

    def as_dict(self) -> dict:
        return {"accuracy": self.accuracy, "precision": self.precision,
                "recall": self.recall, "f1": self.f1,
                "samples": self.samples}


def confusion(samples: Iterable[Sample],
              predictor: str = "algo_open") -> Confusion:
    """Count TP/FP/TN/FN of ``predictor`` against ``ref_open``.

    Samples without a measurement or without the predictor value are
    skipped (never guessed).
    """
    tp = fp = tn = fn = 0
    for sample in samples:
        predicted = getattr(sample, predictor, None)
        measured = sample.ref_open
        if predicted is None or measured is None:
            continue
        if measured and predicted:
            tp += 1
        elif (not measured) and predicted:
            fp += 1
        elif (not measured) and (not predicted):
            tn += 1
        else:
            fn += 1
    counts = Confusion(tp=tp, fp=fp, tn=tn, fn=fn)
    return counts


def metrics(counts: Confusion) -> Metrics:
    """Accuracy, precision, recall, F1 from confusion counts."""
    total = counts.total
    if total == 0:
        return Metrics(None, None, None, None, 0)
    accuracy = (counts.tp + counts.tn) / total
    predicted_pos = counts.tp + counts.fp
    actual_pos = counts.tp + counts.fn
    precision = counts.tp / predicted_pos if predicted_pos else None
    recall = counts.tp / actual_pos if actual_pos else None
    if precision is not None and recall is not None \
            and precision + recall > 0:
        f1 = 2 * precision * recall / (precision + recall)
    else:
        f1 = None
    return Metrics(accuracy, precision, recall, f1, total)


def metrics_for(samples: Iterable[Sample], predictor: str = "algo_open",
                since: Optional[int] = None) -> Metrics:
    """Metrics of ``predictor`` over the samples (optionally from
    ``since`` on, unix seconds)."""
    selected = [s for s in samples
                if since is None or s.ts >= since]
    return metrics(confusion(selected, predictor))
