"""Tests for FR-1: the Rijal et al. (2018) algorithm core."""

import math
import unittest

from owd_core.algorithm import (
    COMF_OFFSET,
    COMF_SLOPE,
    DEADBAND_K,
    DEPARTURE_INTERCEPT,
    DEPARTURE_SLOPE,
    INDOOR_INTERCEPT,
    INDOOR_SLOPE,
    OUTDOOR_INTERCEPT,
    OUTDOOR_SLOPE,
    TRM_ALPHA,
    Hysteresis,
    PREDICTOR_COMFORT_DEPARTURE,
    PREDICTOR_INDOOR,
    PREDICTOR_OUTDOOR,
    RunningMean,
    evaluate,
)

# Independent hand computations (paper coefficients, Eq. 3/4/Table 6).


def _p_from_logit(logit: float) -> float:
    e = math.exp(logit)
    return e / (1.0 + e)


class TestEquations(unittest.TestCase):
    """AC1.5: each equation against independently computed values."""

    def test_comfort_temperature_eq4(self):
        # Tc = 0.481 * Trm + 14.3
        self.assertAlmostEqual(
            0.481 * 10.0 + 14.3, 19.11, places=6)
        trm = 10.0
        result = RunningMean(value=trm)
        evaluated = evaluate(21.0, 10.0, result)
        self.assertAlmostEqual(evaluated.tcomf,
                               COMF_SLOPE * trm + COMF_OFFSET,
                               places=9)

    def test_comfort_departure_predictor(self):
        # logit = 2.020 * Dt - 0.5
        running = RunningMean(value=10.0)
        evaluated = evaluate(21.0, 10.0, running)
        departure = 21.0 - (0.481 * 10.0 + 14.3)
        self.assertAlmostEqual(evaluated.departure, departure,
                               places=9)
        expected = _p_from_logit(
            DEPARTURE_SLOPE * departure + DEPARTURE_INTERCEPT)
        self.assertAlmostEqual(evaluated.probability, expected,
                               places=9)
        self.assertEqual(evaluated.predictor,
                         PREDICTOR_COMFORT_DEPARTURE)

    def test_deadband(self):
        # Deadband of 1.8 K around the departure centerline.
        running = RunningMean(value=10.0)
        tcomf = COMF_SLOPE * 10.0 + COMF_OFFSET
        inside = evaluate(tcomf + 1.0, 10.0, running)
        self.assertTrue(inside.within_deadband)
        outside = evaluate(tcomf + DEADBAND_K + 0.5, 10.0, running)
        self.assertFalse(outside.within_deadband)

    def test_indoor_predictor_eq10(self):
        # logit = 0.349 * Ti - 9.2
        running = RunningMean(value=10.0)
        evaluated = evaluate(24.0, None, running,
                             predictor=PREDICTOR_INDOOR)
        expected = _p_from_logit(
            INDOOR_SLOPE * 24.0 + INDOOR_INTERCEPT)
        self.assertAlmostEqual(evaluated.probability, expected,
                               places=9)

    def test_outdoor_predictor_eq11(self):
        # logit = 0.241 * To - 5.6
        running = RunningMean(value=10.0)
        evaluated = evaluate(21.0, 30.0, running,
                             predictor=PREDICTOR_OUTDOOR)
        expected = _p_from_logit(
            OUTDOOR_SLOPE * 30.0 + OUTDOOR_INTERCEPT)
        self.assertAlmostEqual(evaluated.probability, expected,
                               places=9)

    def test_outdoor_predictor_requires_outdoor(self):
        running = RunningMean(value=10.0)
        with self.assertRaises(ValueError):
            evaluate(21.0, None, running, predictor=PREDICTOR_OUTDOOR)

    def test_probability_bounds(self):
        running = RunningMean(value=0.0)
        cold = evaluate(-50.0, 0.0, running)
        hot = evaluate(80.0, 80.0, running)
        self.assertLessEqual(cold.probability, 0.001)
        self.assertGreaterEqual(hot.probability, 0.999)


class TestRunningMean(unittest.TestCase):
    """AC1.5: exponentially weighted mean, alpha 0.80 (Fig. 9)."""

    def test_alpha_default(self):
        self.assertEqual(RunningMean().alpha, TRM_ALPHA)

    def test_first_observation(self):
        running = RunningMean()
        running.update(10.0, 1000)
        self.assertEqual(running.value, 10.0)
        self.assertEqual(running.ts, 1000)

    def test_update(self):
        running = RunningMean()
        running.update(10.0, 1000)
        running.update(20.0, 2000)
        # (1 - 0.8) * 20 + 0.8 * 10 = 12
        self.assertAlmostEqual(running.value, 12.0, places=9)

    def test_state_roundtrip(self):
        running = RunningMean()
        running.update(10.0, 1000)
        running.update(20.0, 2000)
        restored = RunningMean.from_state(running.state())
        self.assertAlmostEqual(restored.value, 12.0, places=9)
        self.assertEqual(restored.ts, 2000)

    def test_from_state_empty(self):
        restored = RunningMean.from_state(None)
        self.assertIsNone(restored.value)
        restored = RunningMean.from_state({})
        self.assertIsNone(restored.value)


class TestHysteresis(unittest.TestCase):
    """AC1.1: open/close thresholds, previous state kept between."""

    def test_transitions(self):
        hysteresis = Hysteresis(initial=False, open_at=0.55,
                                close_at=0.45)
        self.assertIs(hysteresis.update(0.50), False)
        self.assertIs(hysteresis.update(0.56), True)
        self.assertIs(hysteresis.update(0.50), True)
        self.assertIs(hysteresis.update(0.44), False)

    def test_initial_none_kept(self):
        hysteresis = Hysteresis(open_at=0.55, close_at=0.45)
        self.assertIsNone(hysteresis.update(0.50))
        self.assertIs(hysteresis.update(0.60), True)


if __name__ == "__main__":
    unittest.main()
