"""Behaviour tests for the runtime entity contract (FR-6).

These run against the real Home Assistant entity machinery through
``pytest-homeassistant-custom-component``: entity creation from a
config entry (AC6.2), the throttled event-driven and periodic update
paths (AC6.3), startup restore from the history database (AC6.4),
entity removal on unload (AC6.5), the invalid-source rule (AC7.3)
and options applied after a reload.

Each test uses its own ``storage_dir`` option under the test config
directory so the history databases never leak between tests.
"""

from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.open_window_detection.algorithm import (
    PREDICTOR_INDOOR,
    RunningMean,
    evaluate,
)
from custom_components.open_window_detection.const import (
    CONF_INDOOR_SENSOR,
    CONF_MIN_EVENT_INTERVAL,
    CONF_OUTDOOR_SENSOR,
    CONF_PREDICTOR,
    CONF_SCAN_INTERVAL,
    CONF_STORAGE_DIR,
    CONF_THRESHOLD_CLOSE,
    CONF_THRESHOLD_OPEN,
    CONF_WINDOW_SENSOR,
    DOMAIN,
    HISTORY_FILENAME,
)
from custom_components.open_window_detection.models import Sample
from custom_components.open_window_detection.storage import HistoryStore

INDOOR = "sensor.test_indoor"
OUTDOOR = "sensor.test_outdoor"
WINDOW = "binary_sensor.test_window"
PREFIX = "living_room"  # object ids derived from the entry title

BINARY = f"binary_sensor.{PREFIX}_algorithm"
PROBABILITY = f"sensor.{PREFIX}_algorithm_probability"
COMFORT = f"sensor.{PREFIX}_comfort_temperature"
RUNNING_MEAN = f"sensor.{PREFIX}_running_mean"
ML_BINARY = f"binary_sensor.{PREFIX}_ml"
ML_PROBABILITY = f"sensor.{PREFIX}_ml_probability"
AGREEMENT = f"sensor.{PREFIX}_agreement"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Make the loader scan this repo's custom_components dir."""
    yield


def _entry(name: str, window: bool = False, **options) -> MockConfigEntry:
    data = {
        CONF_INDOOR_SENSOR: INDOOR,
        CONF_OUTDOOR_SENSOR: OUTDOOR,
    }
    if window:
        data[CONF_WINDOW_SENSOR] = WINDOW
    return MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data=data,
        options={CONF_STORAGE_DIR: f"owd_{name}", **options},
    )


def _seed(hass: HomeAssistant, indoor: str = "25.0") -> None:
    """Set the source states; the indoor change triggers one tick."""
    hass.states.async_set(OUTDOOR, "12.0")
    hass.states.async_set(INDOOR, indoor)


async def _setup(hass: HomeAssistant, entry: MockConfigEntry,
                  caplog) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id), (
        f"entry setup failed; state={entry.state}; "
        f"recent log:\n{caplog.text[-1500:]}")
    await hass.async_block_till_done()


async def _unload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def _coordinator(hass: HomeAssistant, entry: MockConfigEntry):
    return hass.data[DOMAIN]["coordinators"][entry.entry_id]


def _probability(indoor: float, predictor: str = "comfort_departure"):
    """Reference probability in percent, as the sensor rounds it."""
    result = evaluate(
        indoor, 12.0, RunningMean(value=12.0), predictor)
    return str(round(result.probability * 100, 2))


async def test_setup_creates_entities(hass: HomeAssistant, caplog) -> None:
    """AC6.2: setup forwards to both platforms and the first source
    change produces the four algorithm entities with states."""
    entry = _entry("entities")
    await _setup(hass, entry, caplog)
    _seed(hass)
    await hass.async_block_till_done()

    binary = hass.states.get(BINARY)
    assert binary is not None
    assert binary.state == "on"
    assert binary.attributes["predictor"] == "comfort_departure"
    assert binary.attributes["probability"] == pytest.approx(
        evaluate(25.0, 12.0, RunningMean(value=12.0)).probability)
    assert hass.states.get(PROBABILITY).state == "99.99"
    assert hass.states.get(COMFORT).state == "20.07"
    assert hass.states.get(RUNNING_MEAN).state == "12.0"
    # no window sensor configured: no comparison entities.
    assert hass.states.get(ML_BINARY) is None
    assert hass.states.get(AGREEMENT) is None

    await _unload(hass, entry)


async def test_window_sensor_adds_comparison_entities(
        hass: HomeAssistant, caplog) -> None:
    """AC6.2/AC3.2 with a window sensor: the ML and agreement
    entities exist; without a trained model the ML binary stays
    unavailable and the coordinator state carries the reason
    (Home Assistant stores no state attributes for unavailable
    entities, so the reason cannot ship as a state attribute)."""
    entry = _entry("comparison", window=True)
    await _setup(hass, entry, caplog)
    _seed(hass)
    hass.states.async_set(WINDOW, "off")
    await hass.async_block_till_done()

    ml = hass.states.get(ML_BINARY)
    assert ml is not None
    assert ml.state == "unavailable"
    coordinator = hass.data[DOMAIN]["coordinators"][entry.entry_id]
    assert coordinator.state.ml_available is False
    assert coordinator.state.ml_reason == "machine learning disabled"
    assert hass.states.get(ML_PROBABILITY) is not None
    assert hass.states.get(AGREEMENT) is not None
    assert hass.states.get(ML_PROBABILITY) is not None
    assert hass.states.get(AGREEMENT) is not None

    await _unload(hass, entry)


async def test_startup_restores_last_sample(hass: HomeAssistant, caplog) -> None:
    """AC6.4: the stored sample restores the entity states without
    waiting for a source change, and a new observation folds in from
    the restored running mean."""
    directory = Path(hass.config.config_dir) / "owd_restore"
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(parents=True)
    store = HistoryStore(directory / HISTORY_FILENAME)
    store.add_sample(Sample(
        ts=1000, indoor=25.0, outdoor=12.0, trm=5.0, tcomf=20.0,
        p_algo=0.9, algo_open=True))
    store.set_json("running_mean", {"value": 5.0, "ts": 1000})
    store.close()

    entry = _entry("restore")
    _seed(hass)
    await _setup(hass, entry, caplog)

    assert hass.states.get(BINARY).state == "on"
    assert hass.states.get(PROBABILITY).state == "90.0"
    assert hass.states.get(COMFORT).state == "20.0"
    assert hass.states.get(RUNNING_MEAN).state == "5.0"

    hass.states.async_set(INDOOR, "26.0")
    await hass.async_block_till_done()
    # (1-0.8)*12 + 0.8*5 = 6.4 folds in from the restored mean.
    assert hass.states.get(RUNNING_MEAN).state == "6.4"

    await _unload(hass, entry)


async def test_event_throttle_and_periodic_refresh(
        hass: HomeAssistant, caplog) -> None:
    """AC6.3: a rapid second change is throttled away, the periodic
    path still ticks."""
    entry = _entry(
        "throttle",
        **{CONF_SCAN_INTERVAL: 5, CONF_MIN_EVENT_INTERVAL: 60})
    await _setup(hass, entry, caplog)
    _seed(hass)
    await hass.async_block_till_done()
    coordinator = _coordinator(hass, entry)
    assert await hass.async_add_executor_job(
        coordinator.store.sample_count) == 1
    assert hass.states.get(PROBABILITY).state == "99.99"

    hass.states.async_set(INDOOR, "30.0")
    await hass.async_block_till_done()
    assert await hass.async_add_executor_job(
        coordinator.store.sample_count) == 1
    assert hass.states.get(PROBABILITY).state == "99.99"

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    assert hass.states.get(PROBABILITY).state == "100.0"

    await _unload(hass, entry)


async def test_invalid_source_keeps_previous_state(
        hass: HomeAssistant, caplog) -> None:
    """AC7.3: an unparsable indoor reading produces no new sample and
    the entities keep their previous state."""
    entry = _entry("invalid", **{CONF_SCAN_INTERVAL: 5})
    await _setup(hass, entry, caplog)
    _seed(hass)
    await hass.async_block_till_done()
    coordinator = _coordinator(hass, entry)
    assert await hass.async_add_executor_job(
        coordinator.store.sample_count) == 1

    hass.states.async_set(INDOOR, "unknown")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()

    assert await hass.async_add_executor_job(
        coordinator.store.sample_count) == 1
    assert hass.states.get(BINARY).state == "on"
    assert hass.states.get(PROBABILITY).state == "99.99"

    await _unload(hass, entry)


async def test_options_applied_after_reload(hass: HomeAssistant, caplog) -> None:
    """Options take effect after a reload: switching the predictor
    to indoor changes the published probability, and the hysteresis
    decision restored from the last sample keeps the binary on
    while the probability sits between the thresholds (AC6.4)."""
    entry = _entry("options", **{CONF_SCAN_INTERVAL: 5})
    await _setup(hass, entry, caplog)
    _seed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(PROBABILITY).state == "99.99"
    assert hass.states.get(BINARY).state == "on"

    hass.config_entries.async_update_entry(
        entry,
        options={**entry.options, CONF_PREDICTOR: PREDICTOR_INDOOR})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    hass.states.async_set(INDOOR, "26.0")
    await hass.async_block_till_done()

    # 46.85 % is between the default thresholds: the binary keeps
    # the decision restored from the stored sample instead of
    # reporting undecided as unavailable.
    assert hass.states.get(BINARY).state == "on"
    assert hass.states.get(BINARY).attributes["predictor"] == "indoor"
    assert hass.states.get(PROBABILITY).state == _probability(
        26.0, PREDICTOR_INDOOR)

    await _unload(hass, entry)


async def test_threshold_options_decide(hass: HomeAssistant, caplog) -> None:
    """FR-1: the threshold options drive the hysteresis decision;
    with the defaults the same reading stays undecided."""
    entry = _entry(
        "thresholds",
        **{CONF_SCAN_INTERVAL: 5,
           CONF_PREDICTOR: PREDICTOR_INDOOR,
           CONF_THRESHOLD_OPEN: 0.4,
           CONF_THRESHOLD_CLOSE: 0.3})
    await _setup(hass, entry, caplog)
    _seed(hass, "26.0")
    await hass.async_block_till_done()

    binary = hass.states.get(BINARY)
    assert binary.state == "on"
    assert binary.attributes["threshold_open"] == 0.4
    assert binary.attributes["threshold_close"] == 0.3
    assert hass.states.get(PROBABILITY).state == _probability(
        26.0, PREDICTOR_INDOOR)

    await _unload(hass, entry)


async def test_unload_removes_entities(hass: HomeAssistant, caplog) -> None:
    """AC6.5: unloading the entry takes the entities off duty; the
    live values are gone. Home Assistant keeps registered entities
    as unavailable rather than deleting their states."""
    entry = _entry("unload")
    await _setup(hass, entry, caplog)
    _seed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(BINARY) is not None

    await _unload(hass, entry)

    for entity_id in (BINARY, PROBABILITY, COMFORT, RUNNING_MEAN):
        state = hass.states.get(entity_id)
        assert state is None or state.state == "unavailable"
