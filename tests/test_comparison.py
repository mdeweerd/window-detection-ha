"""Tests for FR-2: comparison against the measured window sensor."""

import unittest

from owd_core.comparison import (
    Confusion,
    confusion,
    metrics,
    metrics_for,
)
from owd_core.models import Sample


def _sample(ts: int, algo_open=None, ml_open=None, ref_open=None):
    return Sample(
        ts=ts, indoor=21.0, outdoor=15.0, trm=15.0, tcomf=21.5,
        p_algo=0.4, algo_open=algo_open, ml_open=ml_open,
        ref_open=ref_open)


class TestConfusion(unittest.TestCase):
    def test_perfect_agreement(self):
        samples = [
            _sample(1, algo_open=True, ref_open=True),
            _sample(2, algo_open=False, ref_open=False),
            _sample(3, algo_open=True, ref_open=True),
        ]
        counts = confusion(samples)
        self.assertEqual((counts.tp, counts.fp, counts.tn, counts.fn),
                         (2, 0, 1, 0))
        self.assertEqual(counts.total, 3)

    def test_perfect_disagreement(self):
        samples = [
            _sample(1, algo_open=True, ref_open=False),
            _sample(2, algo_open=False, ref_open=True),
        ]
        counts = confusion(samples)
        self.assertEqual((counts.tp, counts.fp, counts.tn, counts.fn),
                         (0, 1, 0, 1))

    def test_mixed(self):
        samples = [
            _sample(1, algo_open=True, ref_open=True),   # tp
            _sample(2, algo_open=True, ref_open=False),  # fp
            _sample(3, algo_open=False, ref_open=False),  # tn
            _sample(4, algo_open=False, ref_open=True),  # fn
        ]
        counts = confusion(samples)
        self.assertEqual((counts.tp, counts.fp, counts.tn, counts.fn),
                         (1, 1, 1, 1))

    def test_skips_unmeasured_or_unpredicted(self):
        # AC2.2: samples without measurement or prediction are not
        # counted, never guessed.
        samples = [
            _sample(1, algo_open=True, ref_open=None),
            _sample(2, algo_open=None, ref_open=True),
            _sample(3, algo_open=True, ref_open=True),
        ]
        counts = confusion(samples)
        self.assertEqual(counts.total, 1)
        self.assertEqual(counts.tp, 1)

    def test_ml_predictor(self):
        samples = [
            _sample(1, ml_open=True, ref_open=True),
            _sample(2, ml_open=True, ref_open=False),
        ]
        counts = confusion(samples, "ml_open")
        self.assertEqual((counts.tp, counts.fp), (1, 1))


class TestMetrics(unittest.TestCase):
    def test_empty(self):
        result = metrics(Confusion())
        self.assertEqual(result.samples, 0)
        self.assertIsNone(result.accuracy)
        self.assertIsNone(result.precision)
        self.assertIsNone(result.recall)
        self.assertIsNone(result.f1)

    def test_perfect(self):
        result = metrics(Confusion(tp=8, fp=0, tn=2, fn=0))
        self.assertEqual(result.accuracy, 1.0)
        self.assertEqual(result.precision, 1.0)
        self.assertEqual(result.recall, 1.0)
        self.assertEqual(result.f1, 1.0)

    def test_no_false_positives_gives_none_precision(self):
        # No positive prediction: precision undefined, not zero.
        result = metrics(Confusion(tp=0, fp=0, tn=5, fn=2))
        self.assertIsNone(result.precision)
        self.assertEqual(result.recall, 0.0)

    def test_f1_none_when_both_zero(self):
        result = metrics(Confusion(tp=0, fp=0, tn=5, fn=0))
        self.assertIsNone(result.precision)
        self.assertIsNone(result.f1)

    def test_mixed_values(self):
        # accuracy 3/5, precision 2/3, recall 2/3, f1 2/3
        result = metrics(Confusion(tp=2, fp=1, tn=1, fn=1))
        self.assertAlmostEqual(result.accuracy, 0.6)
        self.assertAlmostEqual(result.precision, 2 / 3)
        self.assertAlmostEqual(result.recall, 2 / 3)
        self.assertAlmostEqual(result.f1, 2 / 3)

    def test_metrics_for_window(self):
        samples = [
            _sample(1, algo_open=True, ref_open=True),
            _sample(2, algo_open=True, ref_open=False),
            _sample(1000, algo_open=False, ref_open=False),
        ]
        # Window since=1000: only the last sample counts.
        result = metrics_for(samples, since=1000)
        self.assertEqual(result.samples, 1)
        self.assertEqual(result.accuracy, 1.0)
        # Whole history: 2/3.
        result = metrics_for(samples)
        self.assertAlmostEqual(result.accuracy, 2 / 3)

    def test_as_dict(self):
        result = metrics(Confusion(tp=1, fp=1, tn=1, fn=1))
        self.assertEqual(result.as_dict()["samples"], 4)


if __name__ == "__main__":
    unittest.main()
