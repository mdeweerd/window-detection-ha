"""Tests for FR-4: the three-source comparison graph generator."""

import unittest

from owd_core.lovelace import (
    apexcharts_card,
    dashboard_yaml,
    history_card,
)

NAME = "Living room"
ALGO = "binary_sensor.living_room_algorithm"
ALGO_P = "sensor.living_room_algorithm_probability"
ML = "binary_sensor.living_room_ml"
ML_P = "sensor.living_room_ml_probability"
MEASURED = "binary_sensor.living_room_window"


class TestApexChartsCard(unittest.TestCase):
    def test_all_three_sources(self):
        # AC4.4: one series per source, exact entity ids.
        yaml_text = apexcharts_card(
            NAME, MEASURED, ALGO, ALGO_P, ML, ML_P)
        self.assertIn(f"entity: \"{MEASURED}\"", yaml_text)
        self.assertIn(f"entity: \"{ALGO}\"", yaml_text)
        self.assertIn(f"entity: \"{ALGO_P}\"", yaml_text)
        self.assertIn(f"entity: \"{ML}\"", yaml_text)
        self.assertIn(f"entity: \"{ML_P}\"", yaml_text)
        self.assertIn("type: custom:apexcharts-card", yaml_text)
        self.assertEqual(yaml_text.count("- entity:"), 5)

    def test_no_window_sensor(self):
        # AC2.2: no measurement -> no measured series, chart valid.
        yaml_text = apexcharts_card(
            NAME, None, ALGO, ALGO_P, ML, ML_P)
        self.assertNotIn("Measured window", yaml_text)
        self.assertEqual(yaml_text.count("- entity:"), 4)

    def test_no_model_yet(self):
        yaml_text = apexcharts_card(
            NAME, MEASURED, ALGO, ALGO_P, None, None)
        self.assertNotIn("ML probability", yaml_text)
        self.assertEqual(yaml_text.count("- entity:"), 3)

    def test_title_and_name_are_escaped(self):
        yaml_text = apexcharts_card(
            'Ro"om\\1', None, ALGO, ALGO_P, None, None)
        self.assertIn('title: "Ro\\"om\\\\1"', yaml_text)


class TestHistoryCard(unittest.TestCase):
    def test_native_fallback(self):
        yaml_text = history_card(NAME, MEASURED, ALGO, ML)
        self.assertIn("type: history-graph", yaml_text)
        self.assertIn(f"- \"{MEASURED}\"", yaml_text)
        self.assertIn(f"- \"{ALGO}\"", yaml_text)
        self.assertIn(f"- \"{ML}\"", yaml_text)
        self.assertEqual(yaml_text.count("- \""), 3)

    def test_native_fallback_without_ml(self):
        yaml_text = history_card(NAME, MEASURED, ALGO, None)
        self.assertEqual(yaml_text.count("- \""), 2)


class TestDashboardYaml(unittest.TestCase):
    def test_contains_main_and_fallback(self):
        # AC4.2: the service payload proposes both chart variants.
        yaml_text = dashboard_yaml(
            NAME, MEASURED, ALGO, ALGO_P, ML, ML_P)
        self.assertIn("apexcharts-card", yaml_text)
        self.assertIn("# Without apexcharts-card:", yaml_text)
        self.assertIn("history-graph", yaml_text)
        self.assertTrue(yaml_text.endswith("\n"))

    def test_entity_ids_passed_through(self):
        yaml_text = dashboard_yaml(
            NAME, MEASURED, ALGO, ALGO_P, None, None)
        self.assertIn(MEASURED, yaml_text)
        self.assertIn(ALGO, yaml_text)
        self.assertIn(ALGO_P, yaml_text)


if __name__ == "__main__":
    unittest.main()
