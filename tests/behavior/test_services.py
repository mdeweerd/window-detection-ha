"""Service-level behaviour tests for the domain services (FR-7)
and the calibration helper service (FR-8).

They call the real registered services through the HA service bus
against a loaded config entry and a seeded SQLite store: the
Lovelace config response (AC7.1), the CSV export and its NFR-4 path
confinement (AC7.2), delete_data confirmation (AC5.4), the ML
retrain path (AC3.3) and suggest_calibration refusals and
suggestion (AC8.1, AC8.3, AC8.4).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.open_window_detection import algorithm
from custom_components.open_window_detection.const import (
    CONF_INDOOR_SENSOR,
    CONF_ML_ENABLED,
    CONF_OUTDOOR_SENSOR,
    CONF_STORAGE_DIR,
    CONF_THRESHOLD_OPEN,
    CONF_WINDOW_SENSOR,
    DOMAIN,
)
from custom_components.open_window_detection.models import Sample
from custom_components.open_window_detection.storage import HistoryStore

SERVICE_LOVELACE = "lovelace_config"
SERVICE_EXPORT = "export_csv"
SERVICE_DELETE = "delete_data"
SERVICE_RETRAIN = "retrain_ml"
SERVICE_SUGGEST = "suggest_calibration"

ENTRY_DATA = {
    CONF_INDOOR_SENSOR: "sensor.living_indoor",
    CONF_OUTDOOR_SENSOR: "sensor.outdoor",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Make the loader scan this repo's custom_components dir."""
    yield


def _seed(tmp_path: Path, labelled: int = 0) -> None:
    """Pre-seed the history database with ``labelled`` samples,
    alternating open/closed windows (AC8.1 data shape)."""
    store = HistoryStore(tmp_path / "history.db")
    tcomf = algorithm.COMF_SLOPE * 12.0 + algorithm.COMF_OFFSET
    for i in range(labelled):
        ref_open = i % 2 == 0
        store.add_sample(Sample(
            ts=1234567890 + i,
            indoor=26.0 if ref_open else 20.0,
            outdoor=12.0, trm=12.0, tcomf=tcomf,
            p_algo=0.9 if ref_open else 0.1,
            algo_open=ref_open, ref_open=ref_open))
    store.close()


async def _setup(
        hass: HomeAssistant, tmp_path: Path,
        data: dict | None = None,
        options: dict | None = None,
        labelled: int = 0) -> MockConfigEntry:
    _seed(tmp_path, labelled)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data={**ENTRY_DATA, **(data or {})},
        options={CONF_STORAGE_DIR: str(tmp_path), **(options or {})},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.living_indoor", "25.0")
    hass.states.async_set("sensor.outdoor", "12.0")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _call(
        hass: HomeAssistant, service: str,
        data: dict | None = None,
        response: bool = False) -> dict | None:
    return await hass.services.async_call(
        DOMAIN, service, data or {}, blocking=True,
        return_response=response)


async def test_lovelace_config_returns_the_dashboard_yaml(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC7.1: the response carries the dashboard YAML naming the
    configured entities."""
    await _setup(hass, tmp_path,
                  data={CONF_WINDOW_SENSOR: "binary_sensor.living_window"})
    result = await _call(hass, SERVICE_LOVELACE, response=True)
    assert isinstance(result, dict)
    assert "Living room" in result["yaml"]
    assert "binary_sensor.living_window" in result["yaml"]


async def test_unknown_entry_id_is_rejected(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC7.1: an unknown config_entry_id is refused, not silently
    applied to the wrong entry."""
    await _setup(hass, tmp_path)
    with pytest.raises(HomeAssistantError):
        await _call(hass, SERVICE_LOVELACE,
                     {"config_entry_id": "does-not-exist"},
                     response=True)


async def test_export_csv_writes_under_the_config_dir(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC7.2: a relative path exports the seeded rows under the
    Home Assistant config directory."""
    await _setup(hass, tmp_path, labelled=2)
    result = await _call(
        hass, SERVICE_EXPORT, {"path": "history_export.csv"},
        response=True)
    assert isinstance(result, dict)
    assert result["rows"] == 2
    exported = Path(result["path"])
    assert exported.exists()
    assert exported.parent == Path(hass.config.config_dir).resolve()
    assert exported.read_text(encoding="utf-8").splitlines()[0].startswith(
        "ts,indoor,outdoor")


async def test_export_csv_refuses_paths_outside_the_config_dir(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """NFR-4: an absolute path outside the config directory is
    refused, before any file is touched."""
    await _setup(hass, tmp_path)
    with pytest.raises(HomeAssistantError):
        await _call(hass, SERVICE_EXPORT,
                     {"path": "/tmp/escape.csv"}, response=True)
    assert not Path("/tmp/escape.csv").exists()


async def test_delete_data_requires_confirmation(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC5.4: without confirm the service refuses; with confirm it
    empties the history."""
    entry = await _setup(hass, tmp_path, labelled=3)
    store = entry.runtime_data.store
    with pytest.raises(HomeAssistantError):
        await _call(hass, SERVICE_DELETE, {"confirm": False})
    assert await hass.async_add_executor_job(store.samples)
    await _call(hass, SERVICE_DELETE, {"confirm": True})
    assert await hass.async_add_executor_job(store.samples) == []


async def test_retrain_ml_reports_a_refusal_without_failing(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC3.3: the retrain path completes and reports (never raises)
    when the labelled history is too short for a model."""
    await _setup(
        hass, tmp_path,
        data={CONF_WINDOW_SENSOR: "binary_sensor.living_window"},
        options={CONF_ML_ENABLED: True},
        labelled=5)
    await _call(hass, SERVICE_RETRAIN)


async def test_suggest_calibration_refuses_without_a_window_sensor(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC8.4: without a window sensor there is nothing to calibrate
    against; the service explains instead of failing."""
    await _setup(hass, tmp_path)
    result = await _call(hass, SERVICE_SUGGEST, response=True)
    assert isinstance(result, dict)
    assert result["suggestion"] is None
    assert "window sensor" in result["reason"]


async def test_suggest_calibration_refuses_short_histories(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC8.4: fewer than 30 labelled samples is a refusal with the
    documented reason."""
    await _setup(
        hass, tmp_path,
        data={CONF_WINDOW_SENSOR: "binary_sensor.living_window"},
        labelled=10)
    result = await _call(hass, SERVICE_SUGGEST, response=True)
    assert isinstance(result, dict)
    assert result["suggestion"] is None
    assert "at least 30" in result["reason"]


async def test_suggest_calibration_returns_a_suggestion(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC8.1/AC8.3: with 40 alternating labelled samples the service
    returns the best predictor/thresholds; it is a suggestion, the
    entry options stay untouched."""
    entry = await _setup(
        hass, tmp_path,
        data={CONF_WINDOW_SENSOR: "binary_sensor.living_window"},
        labelled=40)
    result = await _call(hass, SERVICE_SUGGEST, response=True)
    assert isinstance(result, dict)
    suggestion = result["suggestion"]
    assert suggestion is not None
    assert suggestion["predictor"] in algorithm.PREDICTORS
    assert 0.0 < suggestion["threshold_open"] <= 1.0
    assert suggestion["threshold_close"] < suggestion["threshold_open"]
    assert suggestion["samples"] == 40
    assert len(suggestion["alternatives"]) == len(algorithm.PREDICTORS)
    # AC8.3: suggested, never applied.
    assert CONF_THRESHOLD_OPEN not in entry.options
