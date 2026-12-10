"""Calibration helper: suggest predictor and thresholds (FR-8).

Replays the stored history through the algorithm for every
predictor and a grid of threshold pairs, scores each combination
against the measured window sensor with the FR-2 metrics and
returns the best (F1 first, accuracy as tie-break). The suggestion
is returned, never applied (AC8.3). Framework-free: standard
library only (NFR-1).
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .algorithm import Hysteresis, PREDICTORS, RunningMean, evaluate
from .comparison import Confusion, Metrics, metrics
from .models import Sample

DEFAULT_MIN_SAMPLES = 30


class NotCalibratableError(RuntimeError):
    """Calibration is refused (no sensor, too few samples, one class)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _default_grid() -> Tuple[Tuple[float, float], ...]:
    """(open, close) pairs: open 0.50..0.95, close 0.05..open-0.05,
    both step 0.05, open always above close (the options flow
    enforces the same rule). Deterministic order."""
    pairs = []
    for i in range(10):
        open_at = round(0.50 + 0.05 * i, 2)
        close_at = 0.05
        while close_at < open_at:
            pairs.append((open_at, close_at))
            close_at = round(close_at + 0.05, 2)
    return tuple(pairs)


THRESHOLD_GRID = _default_grid()


def replay(samples: Sequence[Sample],
            predictor: str) -> List[Tuple[float, Optional[bool]]]:
    """Probability series of ``predictor`` over the stored history.

    Follows the runtime path (AC8.2): the running mean folds over
    the full stored outdoor series (ts ascending, as the storage
    returns it), then evaluate() produces the probability of each
    sample, paired with the measured state when there is one.
    """
    running_mean = RunningMean()
    series: List[Tuple[float, Optional[bool]]] = []
    for sample in samples:
        running_mean.update(sample.outdoor, sample.ts)
        result = evaluate(sample.indoor, sample.outdoor,
                          running_mean, predictor)
        series.append((result.probability, sample.ref_open))
    return series


def score(series: Sequence[Tuple[float, Optional[bool]]],
          threshold_open: float,
          threshold_close: float) -> Metrics:
    """Agreement of one threshold pair over a replayed series.

    The hysteresis state machine runs over every sample (the state
    evolves on unmeasured samples too, exactly as at runtime);
    only labelled samples are counted (FR-2 AC2.2).
    """
    hysteresis = Hysteresis(open_at=threshold_open,
                            close_at=threshold_close)
    tp = fp = tn = fn = 0
    for probability, ref_open in series:
        state = hysteresis.update(probability)
        if ref_open is None or state is None:
            continue
        if ref_open and state:
            tp += 1
        elif (not ref_open) and state:
            fp += 1
        elif (not ref_open) and (not state):
            tn += 1
        else:
            fn += 1
    return metrics(Confusion(tp=tp, fp=fp, tn=tn, fn=fn))


def _rank_key(m: Metrics) -> Tuple[float, float]:
    return (m.f1 if m.f1 is not None else -1.0,
            m.accuracy if m.accuracy is not None else -1.0)


def suggest(samples: Sequence[Sample],
            min_samples: int = DEFAULT_MIN_SAMPLES,
            predictors: Sequence[str] = PREDICTORS,
            grid: Sequence[Tuple[float, float]] = THRESHOLD_GRID
            ) -> dict:
    """Best predictor and thresholds for the stored history (AC8.1).

    Returns a dict: the best combination (predictor, threshold_open,
    threshold_close, accuracy, f1, samples) and the best combination
    per predictor under ``alternatives``. Raises
    NotCalibratableError with a reason on refusal (AC8.4).
    """
    labelled = [s for s in samples if s.ref_open is not None]
    if len(labelled) < min_samples:
        raise NotCalibratableError(
            f"{len(labelled)} labelled sample(s): calibration "
            f"needs at least {min_samples}")
    if not any(s.ref_open for s in labelled):
        raise NotCalibratableError(
            "the labelled history never has the window open")
    if not any(not s.ref_open for s in labelled):
        raise NotCalibratableError(
            "the labelled history never has the window closed")
    best = None
    best_key = None
    best_predictor = None
    alternatives = []
    for predictor in predictors:
        series = replay(samples, predictor)
        local = None
        local_key = None
        for threshold_open, threshold_close in grid:
            m = score(series, threshold_open, threshold_close)
            key = _rank_key(m)
            if local_key is None or key > local_key:
                local = (threshold_open, threshold_close, m)
                local_key = key
        alternatives.append({
            "predictor": predictor,
            "threshold_open": local[0],
            "threshold_close": local[1],
            "accuracy": local[2].accuracy,
            "f1": local[2].f1,
            "samples": local[2].samples,
        })
        if best_key is None or local_key > best_key:
            best = local
            best_key = local_key
            best_predictor = predictor
    return {
        "predictor": best_predictor,
        "threshold_open": best[0],
        "threshold_close": best[1],
        "accuracy": best[2].accuracy,
        "f1": best[2].f1,
        "samples": best[2].samples,
        "alternatives": alternatives,
    }
