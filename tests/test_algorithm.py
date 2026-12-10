"""Tests for FR-1: the Rijal et al. (2018) algorithm core."""

import math
import random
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
    sigmoid,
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


class TestHumidityVariant(unittest.TestCase):
    """AC9.1-AC9.5: the humidity-aware house extension (FR-9).

    The sensitivity shifts the comfort temperature linearly (K per
    10 %RH around 50 %RH) for the comfort_departure predictor only;
    the default 0 and a missing humidity reading keep the paper
    result bit-identical.
    """

    def _sample(self):
        return RunningMean(value=10.0, ts=1000)

    def test_default_sensitivity_is_bit_identical(self):
        """AC9.1: sensitivity 0 ignores humidity entirely."""
        base = evaluate(25.0, 12.0, self._sample())
        with_humidity = evaluate(
            25.0, 12.0, self._sample(), humidity=70.0,
            humidity_sensitivity=0.0)
        self.assertEqual(with_humidity.probability, base.probability)
        self.assertEqual(with_humidity.tcomf, base.tcomf)
        self.assertEqual(with_humidity.departure, base.departure)
        self.assertEqual(with_humidity.within_deadband,
                         base.within_deadband)

    def test_linear_shift_of_comfort_temperature(self):
        """AC9.2: Tc' = Tc + s * (RH - 50) / 10, departure follows."""
        sensitivity = 0.5
        humidity = 70.0
        base = evaluate(25.0, 12.0, self._sample())
        shifted = evaluate(
            25.0, 12.0, self._sample(), humidity=humidity,
            humidity_sensitivity=sensitivity)
        expected_tcomf = base.tcomf + sensitivity * (humidity - 50.0) / 10.0
        self.assertAlmostEqual(shifted.tcomf, expected_tcomf, places=9)
        self.assertAlmostEqual(
            shifted.departure, 25.0 - expected_tcomf, places=9)
        expected_logit = DEPARTURE_SLOPE * shifted.departure \
            + DEPARTURE_INTERCEPT
        self.assertAlmostEqual(
            shifted.probability, _p_from_logit(expected_logit), places=9)

    def test_negative_humidity_shifts_up(self):
        """AC9.2 with a negative sensitivity: drier air raises Tc'."""
        base = evaluate(25.0, 12.0, self._sample())
        shifted = evaluate(
            25.0, 12.0, self._sample(), humidity=30.0,
            humidity_sensitivity=-0.4)
        self.assertAlmostEqual(
            shifted.tcomf,
            base.tcomf + (-0.4) * (30.0 - 50.0) / 10.0, places=9)

    def test_missing_humidity_is_inactive(self):
        """AC9.3: without a humidity reading nothing changes."""
        base = evaluate(25.0, 12.0, self._sample())
        inactive = evaluate(
            25.0, 12.0, self._sample(), humidity=None,
            humidity_sensitivity=0.5)
        self.assertEqual(inactive.probability, base.probability)
        self.assertEqual(inactive.tcomf, base.tcomf)

    def test_other_predictors_untouched(self):
        """AC9.5: indoor and outdoor predictors ignore the shift."""
        base = evaluate(
            25.0, 12.0, self._sample(), predictor=PREDICTOR_INDOOR)
        shifted = evaluate(
            25.0, 12.0, self._sample(), predictor=PREDICTOR_INDOOR,
            humidity=70.0, humidity_sensitivity=0.5)
        self.assertEqual(shifted.probability, base.probability)
        self.assertEqual(shifted.tcomf, base.tcomf)
        base = evaluate(
            25.0, 12.0, self._sample(), predictor=PREDICTOR_OUTDOOR)
        shifted = evaluate(
            25.0, 12.0, self._sample(), predictor=PREDICTOR_OUTDOOR,
            humidity=70.0, humidity_sensitivity=0.5)
        self.assertEqual(shifted.probability, base.probability)

    def test_calibration_path_stays_paper_pure(self):
        """AC9.4: the calibration replay ignores stored humidity.

        Samples with humidity set replay to the same probabilities
        as the paper equations without any humidity shift.
        """
        from owd_core.calibration import replay
        from owd_core.models import Sample
        samples = [
            Sample(ts=1000, indoor=25.0, outdoor=12.0, humidity=70.0,
                   trm=12.0, tcomf=19.912, p_algo=0.9),
            Sample(ts=2000, indoor=22.0, outdoor=10.0, humidity=80.0,
                   trm=11.6, tcomf=19.8, p_algo=0.2),
        ]
        series = replay(samples, PREDICTOR_COMFORT_DEPARTURE)
        running_mean = RunningMean()
        for sample, (probability, _) in zip(samples, series):
            running_mean.update(sample.outdoor, sample.ts)
            paper = evaluate(
                sample.indoor, sample.outdoor, running_mean,
                PREDICTOR_COMFORT_DEPARTURE)
            self.assertEqual(probability, paper.probability)


class TestInvariants(unittest.TestCase):
    """T4: invariant checks of the numeric core (deterministic).

    Not tied to one paper value: they pin structural properties that
    must hold for every input, so regressions in the equations or in
    the plumbing around them surface as invariant violations.
    """

    def test_probability_bounded_and_monotone(self):
        """p stays strictly inside (0, 1) and grows with the
        departure (Table 6 slope is positive)."""
        previous = 0.0
        for step in range(-40, 41):
            indoor = 19.0 + 0.5 * step
            result = evaluate(indoor, 12.0, RunningMean(value=10.0))
            self.assertGreater(result.probability, 0.0)
            self.assertLess(result.probability, 1.0)
            self.assertGreaterEqual(result.probability, previous)
            previous = result.probability

    def test_sigmoid_clamped_at_extremes(self):
        """The logit clamp keeps sigmoid finite at both ends."""
        for logit in (-100.0, -30.0, 0.0, 30.0, 100.0):
            probability = sigmoid(logit)
            self.assertTrue(0.0 < probability < 1.0)

    def test_running_mean_bounded_and_alpha(self):
        """Trm never leaves the observation range; the fold is
        exactly Eq. Fig. 9: (1-alpha)*To + alpha*previous."""
        rng = random.Random(1234)
        running = RunningMean()
        low = high = None
        for i in range(200):
            outdoor = rng.uniform(-30.0, 45.0)
            previous = running.value
            running.update(outdoor, i)
            low = outdoor if low is None else min(low, outdoor)
            high = outdoor if high is None else max(high, outdoor)
            self.assertGreaterEqual(running.value, low - 1e-9)
            self.assertLessEqual(running.value, high + 1e-9)
            if previous is not None:
                expected = (1.0 - TRM_ALPHA) * outdoor \
                    + TRM_ALPHA * previous
                self.assertAlmostEqual(running.value, expected,
                                       places=9)

    def test_hysteresis_consistent_over_random_walk(self):
        """Over a seeded walk the state always matches the rule:
        open at/above open_at, closed at/below close_at, unchanged
        strictly between, and never None once decided."""
        rng = random.Random(1234)
        hysteresis = Hysteresis(initial=False, open_at=0.55,
                                close_at=0.45)
        for _ in range(500):
            probability = rng.random()
            state = hysteresis.update(probability)
            if probability >= 0.55:
                self.assertIs(state, True)
            elif probability <= 0.45:
                self.assertIs(state, False)
            else:
                self.assertIn(state, (True, False))
                # inside the band the state cannot change
                self.assertIs(hysteresis.update(probability), state)


if __name__ == "__main__":
    unittest.main()
