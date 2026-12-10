"""Rijal et al. (2018) adaptive-comfort window-opening algorithm.

Implements the equations of:

    Hom B. Rijal, Michael A. Humphreys, J. Fergus Nicol,
    "Development of a window opening algorithm based on adaptive
    thermal comfort to predict occupant behavior in Japanese
    dwellings", Japan Architectural Review, 2018.
    doi:10.1002/2475-8876.12043

proposed for Home Assistant in
https://github.com/dolezsa/thermal_comfort/issues/143

Provenance of each constant is noted per equation
(docs/ALGORITHM.md carries the full derivation). Framework-free:
imports only the standard library (NFR-1, NFR-8).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

# Eq. 4: Tc = 0.481 * Trm + 14.3 (comfort temperature from the
# exponentially weighted running mean outdoor temperature).
COMF_SLOPE = 0.481
COMF_OFFSET = 14.3

# Table 6: adjusted regression of the window-open logit on the
# temperature departure from the comfort temperature
# (Dt = Ti - Tc): logit = 2.020 * Dt - 0.5 (centerline), deadband
# of 1.8 K either side.
DEPARTURE_SLOPE = 2.020
DEPARTURE_INTERCEPT = -0.5
DEADBAND_K = 1.8

# Eq. 10: logit(p) = 0.349 * Ti - 9.2 (all rooms, indoor air
# temperature, free-running mode).
INDOOR_SLOPE = 0.349
INDOOR_INTERCEPT = -9.2

# Eq. 11: logit(p) = 0.241 * To - 5.6 (all rooms, outdoor air
# temperature, free-running mode).
OUTDOOR_SLOPE = 0.241
OUTDOOR_INTERCEPT = -5.6

# Fig. 9: exponentially weighted running mean with alpha = 0.80.
TRM_ALPHA = 0.80

# House extension (NOT from the paper; the paper names humidity as an
# unmodeled influence, docs/ALGORITHM.md): optional linear shift of
# the comfort temperature with relative humidity.  The sensitivity
# is kelvin per 10 %RH around a 50 %RH midpoint; the default 0.0
# keeps the paper result bit-identical (FR-9 AC9.1).
HUMIDITY_MIDPOINT_RH = 50.0
HUMIDITY_SCALE_RH = 10.0

PREDICTOR_COMFORT_DEPARTURE = "comfort_departure"
PREDICTOR_INDOOR = "indoor"
PREDICTOR_OUTDOOR = "outdoor"
PREDICTORS = (
    PREDICTOR_COMFORT_DEPARTURE,
    PREDICTOR_INDOOR,
    PREDICTOR_OUTDOOR,
)

# Paper Eq. 3: p = e^logit / (1 + e^logit).
MIN_LOGIT = -30.0
MAX_LOGIT = 30.0


def sigmoid(logit: float) -> float:
    """Probability from a logit (paper Eq. 3), clamped for safety."""
    clamped = min(MAX_LOGIT, max(MIN_LOGIT, logit))
    return math.exp(clamped) / (1.0 + math.exp(clamped))


def comfort_temperature(trm: float) -> float:
    """Comfort temperature from the running mean (paper Eq. 4)."""
    return COMF_SLOPE * trm + COMF_OFFSET


def probability_from_logit(logit: float) -> float:
    """Window-open probability from a logit (paper Eq. 3)."""
    return sigmoid(logit)


@dataclass(frozen=True)
class RijalResult:
    """One algorithm evaluation."""

    probability: float
    trm: float
    tcomf: float
    departure: float
    predictor: str
    within_deadband: bool


class RunningMean:
    """Exponentially weighted running mean of the outdoor temperature.

    Paper Fig. 9 uses alpha = 0.80 on daily values (EN 16798-1 style).
    The update stays faithful to that semantics: each call is one
    observation of the outdoor temperature, weighted by ``alpha``.

    The state (mean, last timestamp) is small and serialisable so the
    storage layer can persist it across restarts (FR-5 AC5.3).
    """

    def __init__(self, alpha: float = TRM_ALPHA, value: Optional[float] = None,
                 ts: Optional[int] = None) -> None:
        self.alpha = float(alpha)
        self.value = value
        self.ts = ts

    def update(self, outdoor: float, ts: int) -> None:
        """Fold one outdoor temperature observation in."""
        if self.value is None:
            self.value = float(outdoor)
        else:
            self.value = (1.0 - self.alpha) * float(outdoor) \
                + self.alpha * self.value
        self.ts = int(ts)

    def state(self) -> dict:
        """Serialisable state for persistence."""
        return {"value": self.value, "ts": self.ts}

    @classmethod
    def from_state(cls, state: Optional[dict]) -> "RunningMean":
        if not state or state.get("value") is None:
            return cls()
        return cls(value=float(state["value"]),
                   ts=int(state["ts"]) if state.get("ts") is not None
                   else None)


def evaluate(indoor: float, outdoor: Optional[float],
             running_mean: RunningMean,
             predictor: str = PREDICTOR_COMFORT_DEPARTURE,
             humidity: Optional[float] = None,
             humidity_sensitivity: float = 0.0) -> RijalResult:
    """Evaluate the algorithm for one observation.

    ``outdoor`` is required by the comfort_departure predictor (the
    running mean is its input); the indoor and outdoor predictors only
    need their own temperature, but the running mean and comfort
    temperature are always reported for the diagnostic entities
    (FR-1 AC1.4).

    ``humidity_sensitivity`` is a house extension (FR-9), not a paper
    equation: with a non-zero sensitivity and a humidity reading it
    shifts the comfort temperature linearly, and only for the
    comfort_departure predictor; the default 0.0 reproduces the
    paper equations bit-identically.
    """
    trm = running_mean.value if running_mean.value is not None \
        else outdoor
    if trm is None:
        raise ValueError(
            "no running mean yet: the outdoor temperature is required")
    tcomf = comfort_temperature(trm)
    if (predictor == PREDICTOR_COMFORT_DEPARTURE
            and humidity_sensitivity
            and humidity is not None):
        tcomf = tcomf + humidity_sensitivity \
            * (humidity - HUMIDITY_MIDPOINT_RH) / HUMIDITY_SCALE_RH
    departure = indoor - tcomf
    if predictor == PREDICTOR_COMFORT_DEPARTURE:
        logit = DEPARTURE_SLOPE * departure + DEPARTURE_INTERCEPT
    elif predictor == PREDICTOR_INDOOR:
        logit = INDOOR_SLOPE * indoor + INDOOR_INTERCEPT
    elif predictor == PREDICTOR_OUTDOOR:
        if outdoor is None:
            raise ValueError("the outdoor predictor needs the outdoor "
                             "temperature")
        logit = OUTDOOR_SLOPE * outdoor + OUTDOOR_INTERCEPT
    else:
        raise ValueError(f"unknown predictor: {predictor}")
    probability = probability_from_logit(logit)
    within = (predictor == PREDICTOR_COMFORT_DEPARTURE
              and abs(departure) <= DEADBAND_K)
    return RijalResult(
        probability=probability,
        trm=trm,
        tcomf=tcomf,
        departure=departure,
        predictor=predictor,
        within_deadband=within,
    )


class Hysteresis:
    """Binary window-state decision with hysteresis (FR-1 AC1.1).

    ``open_at``/``close_at`` are probabilities; between them the
    previous state is kept.
    """

    def __init__(self, initial: Optional[bool] = None,
                 open_at: float = 0.55, close_at: float = 0.45) -> None:
        self.state = initial
        self.open_at = float(open_at)
        self.close_at = float(close_at)

    def update(self, probability: float) -> Optional[bool]:
        """Apply the thresholds, return the (possibly unchanged) state."""
        if probability >= self.open_at:
            self.state = True
        elif probability <= self.close_at:
            self.state = False
        return self.state
