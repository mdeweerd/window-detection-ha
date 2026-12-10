"""Machine learning from stored history (FR-3).

Deterministic, dependency-free logistic regression trained against
the measured window sensor: standardised features, L2 regularisation,
capped iterations (NFR-6). Framework-free: standard library only
(NFR-1). The model itself is persisted by storage.HistoryStore.
"""

from __future__ import annotations

import math
from typing import List, Optional

from .models import MlModel, Sample

# Feature names and their extractors from a sample. The order is the
# model's feature order and is stored with the model.
FEATURES = (
    "indoor",
    "outdoor",
    "humidity",
    "trm",
    "tcomf",
    "departure",
    "hour_sin",
    "hour_cos",
)

DEFAULT_MIN_SAMPLES = 200
DEFAULT_MAX_ITERATIONS = 400
DEFAULT_LEARNING_RATE = 0.1
DEFAULT_L2 = 0.01
EARLY_STOP_DELTA = 1e-6


class NotTrainableError(RuntimeError):
    """Training is refused (too few samples or a single class)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def feature_vector(sample: Sample, humidity_mean: float) -> List[float]:
    """Feature vector of one sample; missing humidity is imputed with
    ``humidity_mean`` (the training-set mean)."""
    hour = (sample.ts % 86400) / 3600.0
    humidity = sample.humidity if sample.humidity is not None \
        else humidity_mean
    departure = sample.indoor - sample.tcomf
    return [
        sample.indoor,
        sample.outdoor,
        humidity,
        sample.trm,
        sample.tcomf,
        departure,
        math.sin(2.0 * math.pi * hour / 24.0),
        math.cos(2.0 * math.pi * hour / 24.0),
    ]


def train(samples: List[Sample],
          min_samples: int = DEFAULT_MIN_SAMPLES,
          max_iterations: int = DEFAULT_MAX_ITERATIONS,
          learning_rate: float = DEFAULT_LEARNING_RATE,
          l2: float = DEFAULT_L2) -> MlModel:
    """Train a logistic regression on the labelled samples.

    Raises NotTrainableError when the fixture is not trainable
    (FR-3 AC3.5).
    """
    labelled = [s for s in samples if s.ref_open is not None]
    if len(labelled) < max(2, min_samples):
        raise NotTrainableError(
            f"only {len(labelled)} labelled samples, "
            f"{min_samples} required")
    classes = {s.ref_open for s in labelled}
    if len(classes) < 2:
        raise NotTrainableError(
            "the labelled history contains a single class")

    humidity_values = [s.humidity for s in labelled
                       if s.humidity is not None]
    humidity_mean = (sum(humidity_values) / len(humidity_values)
                    if humidity_values else 50.0)

    vectors = [feature_vector(s, humidity_mean) for s in labelled]
    targets = [1.0 if s.ref_open else 0.0 for s in labelled]

    dim = len(FEATURES)
    means = [sum(v[i] for v in vectors) / len(vectors)
             for i in range(dim)]
    stds = []
    for i in range(dim):
        variance = sum((v[i] - means[i]) ** 2 for v in vectors) \
            / len(vectors)
        stds.append(math.sqrt(variance) if variance > 0 else 1.0)

    scaled = [[(v[i] - means[i]) / stds[i] for i in range(dim)]
              for v in vectors]

    weights = [0.0] * dim
    bias = 0.0
    previous_loss: Optional[float] = None
    rows = len(scaled)
    for _ in range(max_iterations):
        gradients = [0.0] * dim
        bias_gradient = 0.0
        loss = 0.0
        for vector, target in zip(scaled, targets):
            logit = bias + sum(w * x for w, x in zip(weights, vector))
            probability = 1.0 / (1.0 + math.exp(-_clamp(logit)))
            error = probability - target
            for i in range(dim):
                gradients[i] += error * vector[i]
            bias_gradient += error
            loss -= (target * _log(probability)
                     + (1.0 - target) * _log(1.0 - probability))
        loss = loss / rows
        for i in range(dim):
            weights[i] -= learning_rate * (gradients[i] / rows
                                           + l2 * weights[i])
        bias -= learning_rate * bias_gradient / rows
        if previous_loss is not None \
                and abs(previous_loss - loss) < EARLY_STOP_DELTA:
            previous_loss = loss
            break
        previous_loss = loss

    return MlModel(
        features=list(FEATURES),
        means=means,
        stds=stds,
        weights=weights,
        bias=bias,
        train_rows=len(labelled),
        metrics={},
    )


def predict_proba(model: MlModel, sample: Sample,
                  humidity_mean: float = 50.0) -> float:
    """Window-open probability of one sample under ``model``."""
    vector = feature_vector(sample, humidity_mean)
    scaled = [(x - m) / s for x, m, s
              in zip(vector, model.means, model.stds)]
    logit = model.bias + sum(w * x for w, x
                             in zip(model.weights, scaled))
    return 1.0 / (1.0 + math.exp(-_clamp(logit)))


def model_to_storage(model: MlModel) -> dict:
    """Serialise a model for HistoryStore.save_model."""
    return {
        "means": model.means,
        "stds": model.stds,
        "weights": model.weights,
        "bias": model.bias,
    }


def model_from_storage(blob: dict, train_rows: int, metrics: dict,
                       created: str) -> MlModel:
    """Rebuild a model from HistoryStore.active_model() output."""
    return MlModel(
        features=list(FEATURES),
        means=blob["means"],
        stds=blob["stds"],
        weights=blob["weights"],
        bias=blob["bias"],
        train_rows=train_rows,
        metrics=metrics,
        created=created,
    )


def _clamp(value: float, low: float = -30.0, high: float = 30.0) -> float:
    return min(high, max(low, value))


def _log(value: float) -> float:
    return math.log(value if value > 1e-12 else 1e-12)
