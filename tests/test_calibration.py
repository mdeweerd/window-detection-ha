"""Tests for FR-8: calibration helper."""

import unittest

from owd_core import algorithm
from owd_core.calibration import (
    DEFAULT_MIN_SAMPLES,
    NotCalibratableError,
    THRESHOLD_GRID,
    replay,
    score,
    suggest,
)
from owd_core.models import Sample


def _sample(ts, indoor, outdoor, ref_open=None):
    return Sample(
        ts=ts, indoor=indoor, outdoor=outdoor, trm=outdoor,
        tcomf=algorithm.comfort_temperature(outdoor), p_algo=0.4,
        ref_open=ref_open)


def _history(n=40, indoor=(28.0, 16.0), outdoor=15.0):
    """Labelled history: the window is open on even steps, whose
    indoor temperature is the high one (the indoor predictor
    separates this pattern cleanly)."""
    samples = []
    for i in range(n):
        ref_open = i % 2 == 0
        samples.append(_sample(1000 + 60 * i, indoor[i % 2],
                               outdoor, ref_open))
    return samples


class TestGrid(unittest.TestCase):
    def test_grid_invariants(self):
        self.assertEqual(len(THRESHOLD_GRID), 135)
        for open_at, close_at in THRESHOLD_GRID:
            self.assertGreater(open_at, close_at)
            self.assertAlmostEqual(open_at * 20 % 1, 0.0)
            self.assertAlmostEqual(close_at * 20 % 1, 0.0)
        self.assertIn((0.55, 0.45), THRESHOLD_GRID)
        self.assertIn((0.50, 0.05), THRESHOLD_GRID)
        self.assertIn((0.95, 0.90), THRESHOLD_GRID)


class TestReplay(unittest.TestCase):
    def test_indoor_replay_matches_the_equation(self):
        history = _history()
        series = replay(history, algorithm.PREDICTOR_INDOOR)
        self.assertEqual(len(series), len(history))
        for (probability, ref_open), sample in zip(series, history):
            expected = algorithm.probability_from_logit(
                algorithm.INDOOR_SLOPE * sample.indoor
                + algorithm.INDOOR_INTERCEPT)
            self.assertAlmostEqual(probability, expected)
            self.assertEqual(ref_open, sample.ref_open)

    def test_outdoor_replay_matches_the_equation(self):
        history = _history()
        series = replay(history, algorithm.PREDICTOR_OUTDOOR)
        for probability, _ in series:
            expected = algorithm.probability_from_logit(
                algorithm.OUTDOOR_SLOPE * 15.0
                + algorithm.OUTDOOR_INTERCEPT)
            self.assertAlmostEqual(probability, expected)


class TestScore(unittest.TestCase):
    def test_perfect_series(self):
        series = [(0.9, True), (0.1, False)] * 10
        m = score(series, 0.55, 0.45)
        self.assertEqual(m.accuracy, 1.0)
        self.assertEqual(m.f1, 1.0)
        self.assertEqual(m.samples, 20)

    def test_unmeasured_samples_evolve_the_machine_only(self):
        # The state machine runs on unmeasured samples (AC8.2) but
        # they are never counted (FR-2 AC2.2).
        series = [(0.9, None), (0.9, True), (0.9, None), (0.9, True)]
        m = score(series, 0.55, 0.45)
        self.assertEqual((m.samples, m.f1), (2, 1.0))

    def test_initial_none_state_is_not_counted(self):
        # Between the thresholds the state stays None: the labelled
        # sample is skipped, exactly as at runtime.
        series = [(0.50, True)]
        m = score(series, 0.55, 0.45)
        self.assertEqual(m.samples, 0)


class TestSuggest(unittest.TestCase):
    def test_separable_history(self):
        suggestion = suggest(_history())
        self.assertEqual(suggestion["predictor"],
                         algorithm.PREDICTOR_COMFORT_DEPARTURE)
        self.assertEqual(suggestion["f1"], 1.0)
        self.assertGreater(suggestion["threshold_open"],
                          suggestion["threshold_close"])
        self.assertEqual(len(suggestion["alternatives"]), 3)
        for alt in suggestion["alternatives"]:
            # f1 is None when a predictor never separates (a
            # constant probability can only predict one class).
            self.assertTrue(alt["f1"] is None or alt["f1"] >= 0.0)

    def test_outdoor_pattern_picks_the_outdoor_predictor(self):
        # Constant indoor (the indoor predictor cannot separate),
        # comfort departure washed out by the folded running mean:
        # only the outdoor predictor separates the pattern.
        samples = []
        for i in range(40):
            outdoor = 28.0 if i % 2 == 0 else 8.0
            samples.append(_sample(1000 + 60 * i, 22.0, outdoor,
                                  i % 2 == 0))
        suggestion = suggest(samples)
        self.assertEqual(suggestion["predictor"],
                         algorithm.PREDICTOR_OUTDOOR)
        self.assertEqual(suggestion["f1"], 1.0)

    def test_deterministic(self):
        history = _history()
        self.assertEqual(suggest(history), suggest(history))

    def test_refuses_too_few_labelled_samples(self):
        with self.assertRaises(NotCalibratableError) as ctx:
            suggest(_history(n=DEFAULT_MIN_SAMPLES - 1))
        self.assertIn("at least", ctx.exception.reason)

    def test_refuses_unmeasured_history(self):
        history = _history()
        samples = [Sample(ts=s.ts, indoor=s.indoor, outdoor=s.outdoor,
                          trm=s.trm, tcomf=s.tcomf, p_algo=s.p_algo)
                   for s in history]
        with self.assertRaises(NotCalibratableError) as ctx:
            suggest(samples)
        self.assertIn("at least", ctx.exception.reason)

    def test_refuses_single_class_open(self):
        samples = [_sample(1000 + 60 * i, 28.0, 15.0, True)
                   for i in range(40)]
        with self.assertRaises(NotCalibratableError) as ctx:
            suggest(samples)
        self.assertIn("never has the window closed",
                      ctx.exception.reason)

    def test_refuses_single_class_closed(self):
        samples = [_sample(1000 + 60 * i, 16.0, 15.0, False)
                   for i in range(40)]
        with self.assertRaises(NotCalibratableError) as ctx:
            suggest(samples)
        self.assertIn("never has the window open",
                      ctx.exception.reason)


if __name__ == "__main__":
    unittest.main()
