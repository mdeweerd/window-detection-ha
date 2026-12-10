"""Tests for FR-3: machine learning from stored history."""

import math
import tempfile
import unittest
from pathlib import Path

from owd_core import ml
from owd_core.models import Sample
from owd_core.storage import HistoryStore


def _fixture(count: int = 240, min_samples: int = 10) -> list:
    """Deterministic, linearly separable labelled history: windows
    open when the room is warm, closed when cold."""
    samples = []
    for i in range(count):
        warm = i % 2 == 0
        indoor = 26.0 if warm else 18.0
        outdoor = 22.0 if warm else 10.0
        samples.append(Sample(
            ts=1_000_000 + i * 3600,
            indoor=indoor,
            outdoor=outdoor,
            trm=outdoor,
            tcomf=0.481 * outdoor + 14.3,
            p_algo=0.5,
            algo_open=warm,
            ref_open=warm,
        ))
    return samples


class TestFeatures(unittest.TestCase):
    def test_feature_vector_order(self):
        sample = _fixture(2)[0]
        vector = ml.feature_vector(sample, humidity_mean=50.0)
        self.assertEqual(len(vector), len(ml.FEATURES))
        self.assertEqual(vector[0], sample.indoor)
        self.assertEqual(vector[1], sample.outdoor)
        # Missing humidity imputed with the training mean.
        self.assertEqual(vector[2], 50.0)
        # Time of day encoded on the unit circle.
        hour = (sample.ts % 86400) / 3600.0
        self.assertAlmostEqual(
            vector[6], math.sin(2.0 * math.pi * hour / 24.0))
        self.assertAlmostEqual(
            vector[7], math.cos(2.0 * math.pi * hour / 24.0))


class TestTrain(unittest.TestCase):
    def test_separable_fixture_is_learned(self):
        # AC3.5: training separates the classes.
        samples = _fixture()
        model = ml.train(samples, min_samples=10)
        correct = 0
        for sample in samples:
            probability = ml.predict_proba(model, sample)
            if (probability >= 0.5) == bool(sample.ref_open):
                correct += 1
        self.assertGreaterEqual(correct / len(samples), 0.95)

    def test_zero_variance_feature_falls_back_to_std_one(self):
        # T5: a constant feature column (variance 0) must not
        # divide by zero: the scaler falls back to std 1.0 and
        # training still separates the classes on the other
        # features.
        samples = []
        for i in range(40):
            warm = i % 2 == 0
            samples.append(Sample(
                ts=1_000_000 + i * 3600,
                indoor=26.0 if warm else 18.0,
                outdoor=12.0,
                trm=12.0,
                tcomf=0.481 * 12.0 + 14.3,
                p_algo=0.5,
                algo_open=warm,
                ref_open=warm,
            ))
        model = ml.train(samples, min_samples=10)
        outdoor_index = ml.FEATURES.index("outdoor")
        self.assertEqual(model.stds[outdoor_index], 1.0)
        correct = 0
        for sample in samples:
            probability = ml.predict_proba(model, sample)
            if (probability >= 0.5) == bool(sample.ref_open):
                correct += 1
        self.assertGreaterEqual(correct / len(samples), 0.95)

    def test_probability_is_bounded(self):
        model = ml.train(_fixture(), min_samples=10)
        for sample in _fixture():
            probability = ml.predict_proba(model, sample)
            self.assertGreaterEqual(probability, 0.0)
            self.assertLessEqual(probability, 1.0)

    def test_refuses_too_few_samples(self):
        samples = _fixture(count=20)
        with self.assertRaises(ml.NotTrainableError) as caught:
            ml.train(samples, min_samples=200)
        self.assertIn("required", caught.exception.reason)

    def test_refuses_single_class(self):
        # AC3.5: single-class history is refused cleanly.
        samples = [s for s in _fixture(count=40) if not s.ref_open]
        with self.assertRaises(ml.NotTrainableError) as caught:
            ml.train(samples, min_samples=10)
        self.assertIn("single class", caught.exception.reason)

    def test_unlabelled_samples_are_not_counted(self):
        from dataclasses import replace

        samples = _fixture(count=30)
        samples = [replace(s, ref_open=None) for s in samples]
        with self.assertRaises(ml.NotTrainableError):
            ml.train(samples, min_samples=10)


class TestPersistence(unittest.TestCase):
    def test_storage_roundtrip_identical_predictions(self):
        # AC3.5: persistence round-trip reproduces predictions.
        samples = _fixture()
        model = ml.train(samples, min_samples=10)
        with tempfile.TemporaryDirectory() as tmp:
            store = HistoryStore(Path(tmp) / "history.db")
            self.addCleanup(store.close)
            store.save_model(
                model.features, ml.model_to_storage(model),
                model.train_rows, model.metrics, "2026-12-09")
            active = store.active_model()
        restored = ml.model_from_storage(
            active["weights"], active["train_rows"],
            active["metrics"], active["created"])
        for sample in samples:
            self.assertEqual(
                ml.predict_proba(model, sample),
                ml.predict_proba(restored, sample))

    def test_model_to_storage_keys(self):
        model = ml.train(_fixture(20), min_samples=10)
        blob = ml.model_to_storage(model)
        self.assertEqual(
            sorted(blob), ["bias", "means", "stds", "weights"])


if __name__ == "__main__":
    unittest.main()
