"""Entity-level behaviour tests for the runtime contract (FR-6).

They exercise the real setup path: coordinator, SQLite store under a
temporary directory, event-driven updates and the entity platforms
(AC6.2, AC6.3, AC6.4, AC6.5, AC7.3). The flow behaviour lives in
test_flows.py; the service behaviour in test_services.py.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.open_window_detection import algorithm
from custom_components.open_window_detection.const import (
    CONF_INDOOR_SENSOR,
    CONF_MIN_EVENT_INTERVAL,
    CONF_OUTDOOR_SENSOR,
    CONF_SCAN_INTERVAL,
    CONF_STORAGE_DIR,
    CONF_THRESHOLD_CLOSE,
    CONF_THRESHOLD_OPEN,
    CONF_WINDOW_SENSOR,
    DEFAULT_THRESHOLD_CLOSE,
    DEFAULT_THRESHOLD_OPEN,
    DOMAIN,
    UID_ALGORITHM,
    UID_ML,
    UID_PROBABILITY,
    UID_PROBABILITY_ML,
    UID_AGREEMENT,
)
from custom_components.open_window_detection.models import Sample
from custom_components.open_window_detection.storage import HistoryStore


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Make the loader scan this repo's custom_components dir."""
    yield


ENTRY_DATA = {
    CONF_INDOOR_SENSOR: "sensor.living_indoor",
    CONF_OUTDOOR_SENSOR: "sensor.outdoor",
}


def _uid(entry: MockConfigEntry, suffix: str) -> str:
    return f"{entry.entry_id}_{suffix}"


def _entity_id(hass: HomeAssistant, platform: str, uid: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, uid)


async def _setup(
    hass: HomeAssistant,
    tmp_path: Path,
    data: dict | None = None,
    options: dict | None = None,
    sources: bool = True,
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data={**ENTRY_DATA, **(data or {})},
        options={CONF_STORAGE_DIR: str(tmp_path), **(options or {})},
    )
    entry.add_to_hass(hass)
    if sources:
        hass.states.async_set("sensor.living_indoor", "25.0")
        hass.states.async_set("sensor.outdoor", "12.0")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _tick(hass: HomeAssistant, indoor: str = "25.1") -> None:
    """Fire one source change event and let the tick settle."""
    hass.states.async_set("sensor.living_indoor", indoor)
    await hass.async_block_till_done()


async def test_setup_creates_the_entity_set(hass: HomeAssistant,
                                            tmp_path: Path) -> None:
    """AC6.2: the algorithm, probability and diagnostics entities
    exist; agreement and ML only with a window sensor."""
    entry = await _setup(hass, tmp_path)
    assert _entity_id(hass, "binary_sensor", _uid(entry, UID_ALGORITHM))
    assert _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY))
    assert _entity_id(hass, "sensor", _uid(entry, "comfort"))
    assert _entity_id(hass, "sensor", _uid(entry, "trm"))
    # No window sensor: no agreement and no ML entities.
    assert not _entity_id(hass, "sensor", _uid(entry, UID_AGREEMENT))
    assert not _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY_ML))
    assert not _entity_id(hass, "binary_sensor", _uid(entry, UID_ML))

    entry = await _setup(
        hass, tmp_path / "window",
        data={CONF_WINDOW_SENSOR: "binary_sensor.living_window"})
    hass.states.async_set("binary_sensor.living_window", "on")
    await hass.async_block_till_done()
    assert _entity_id(hass, "sensor", _uid(entry, UID_AGREEMENT))
    assert _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY_ML))
    assert _entity_id(hass, "binary_sensor", _uid(entry, UID_ML))


async def test_source_change_updates_the_entities(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC6.3: one source event drives the whole entity set with the
    paper equations (first running-mean observation)."""
    entry = await _setup(
        hass, tmp_path, options={CONF_MIN_EVENT_INTERVAL: 0})
    probability_id = _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY))
    comfort_id = _entity_id(hass, "sensor", _uid(entry, "comfort"))
    trm_id = _entity_id(hass, "sensor", _uid(entry, "trm"))
    binary_id = _entity_id(
        hass, "binary_sensor", _uid(entry, UID_ALGORITHM))
    # No sample yet: the entity wrote its initial unavailable state
    # (awaited first update) and no event has arrived (AC6.4 side).
    assert hass.states.get(probability_id).state == "unavailable"

    await _tick(hass, "25.1")

    tcomf = algorithm.COMF_SLOPE * 12.0 + algorithm.COMF_OFFSET
    departure = 25.1 - tcomf
    expected = algorithm.probability_from_logit(
        algorithm.DEPARTURE_SLOPE * departure
        + algorithm.DEPARTURE_INTERCEPT)
    assert float(hass.states.get(probability_id).state) == pytest.approx(
        round(expected * 100.0, 2))
    assert hass.states.get(comfort_id).state == str(round(tcomf, 2))
    assert hass.states.get(trm_id).state == "12.0"
    assert hass.states.get(binary_id).state == "on"

    # A second event folds the running mean (alpha 0.80).
    hass.states.async_set("sensor.outdoor", "14.0")
    await hass.async_block_till_done()
    assert hass.states.get(trm_id).state == "12.4"


async def test_invalid_sources_keep_the_previous_state(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC7.3/NFR-4: unavailable, non-numeric, NaN and out-of-bounds
    sources leave the previous state and never raise."""
    entry = await _setup(hass, tmp_path)
    probability_id = _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY))
    await _tick(hass, "25.1")
    good = hass.states.get(probability_id).state
    assert good != "unavailable"

    for bad in ("unavailable", "unknown", "abc", "NaN", "inf", "-100.0",
                "900.0"):
        hass.states.async_set("sensor.living_indoor", bad)
        await hass.async_block_till_done()
        assert hass.states.get(probability_id).state == good

    # A missing outdoor reading blocks the comfort_departure tick too.
    for bad in ("unavailable", "unknown"):
        hass.states.async_set("sensor.outdoor", bad)
        await hass.async_block_till_done()
        assert hass.states.get(probability_id).state == good


async def test_startup_restores_the_last_sample(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC6.4: the entities come up with the stored sample, before any
    source event fires."""
    store = HistoryStore(tmp_path / "history.db")
    store.add_sample(Sample(
        ts=1234567890, indoor=24.0, outdoor=12.0, trm=11.0,
        tcomf=19.591, p_algo=0.9, algo_open=True))
    store.set_json("running_mean", {"value": 11.0, "ts": 1234567890})
    store.close()

    entry = await _setup(hass, tmp_path, sources=False)
    probability_id = _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY))
    comfort_id = _entity_id(hass, "sensor", _uid(entry, "comfort"))
    binary_id = _entity_id(
        hass, "binary_sensor", _uid(entry, UID_ALGORITHM))
    assert hass.states.get(probability_id).state == "90.0"
    assert hass.states.get(comfort_id).state == "19.59"
    assert hass.states.get(binary_id).state == "on"


async def test_events_within_the_minimum_interval_are_skipped(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC6.3: the event path is throttled to min_event_interval."""
    entry = await _setup(hass, tmp_path)
    probability_id = _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY))
    await _tick(hass, "25.1")
    first = hass.states.get(probability_id).state

    await _tick(hass, "10.0")
    assert hass.states.get(probability_id).state == first

    # With the minimum at 0 both rapid events are processed.
    entry = await _setup(
        hass, tmp_path / "fast", options={CONF_MIN_EVENT_INTERVAL: 0})
    probability_id = _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY))
    await _tick(hass, "25.1")
    first = hass.states.get(probability_id).state
    await _tick(hass, "10.0")
    second = hass.states.get(probability_id).state
    assert second != first
    tcomf = algorithm.COMF_SLOPE * 12.0 + algorithm.COMF_OFFSET
    departure = 10.0 - tcomf
    expected = algorithm.probability_from_logit(
        algorithm.DEPARTURE_SLOPE * departure
        + algorithm.DEPARTURE_INTERCEPT)
    assert float(second) == pytest.approx(round(expected * 100.0, 2))


async def test_unload_removes_the_entities(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC6.5: unloading the entry removes the entities from the
    state machine."""
    entry = await _setup(hass, tmp_path)
    probability_id = _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY))
    binary_id = _entity_id(
        hass, "binary_sensor", _uid(entry, UID_ALGORITHM))
    await _tick(hass, "25.1")
    assert hass.states.get(probability_id) is not None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    for entity_id in (probability_id, binary_id):
        state = hass.states.get(entity_id)
        # Registry-backed entities keep an unavailable placeholder
        # after unload; the live value must be gone either way.
        assert state is None or state.state == STATE_UNAVAILABLE


async def test_periodic_refresh_updates_the_entities(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC6.3: without any source event, the periodic refresh reads
    the sources and publishes a full entity set."""
    entry = await _setup(
        hass, tmp_path, options={CONF_SCAN_INTERVAL: 2})
    probability_id = _entity_id(hass, "sensor", _uid(entry, UID_PROBABILITY))
    comfort_id = _entity_id(hass, "sensor", _uid(entry, "comfort"))
    binary_id = _entity_id(
        hass, "binary_sensor", _uid(entry, UID_ALGORITHM))
    assert hass.states.get(probability_id).state == "unavailable"

    async_fire_time_changed(
        hass, dt_util.utcnow() + timedelta(seconds=3))
    # HA 2026.10 runs interval jobs as background tasks which
    # async_block_till_done ignores by default; wait for them so
    # the periodic tick is guaranteed to finish before reading.
    await hass.async_block_till_done(wait_background_tasks=True)

    # First running-mean observation on the seeded sources (25.0
    # indoor, 12.0 outdoor): the paper equations apply.
    tcomf = algorithm.COMF_SLOPE * 12.0 + algorithm.COMF_OFFSET
    departure = 25.0 - tcomf
    expected = algorithm.probability_from_logit(
        algorithm.DEPARTURE_SLOPE * departure
        + algorithm.DEPARTURE_INTERCEPT)
    assert float(hass.states.get(probability_id).state) == pytest.approx(
        round(expected * 100.0, 2))
    assert hass.states.get(comfort_id).state == str(round(tcomf, 2))
    assert hass.states.get(binary_id).state in ("on", "off")


async def test_options_applied_after_reload(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """AC6.3: changed entry options take effect after a reload."""
    entry = await _setup(hass, tmp_path)
    binary_id = _entity_id(
        hass, "binary_sensor", _uid(entry, UID_ALGORITHM))
    await _tick(hass, "25.1")
    attributes = hass.states.get(binary_id).attributes
    assert attributes["threshold_open"] == DEFAULT_THRESHOLD_OPEN
    assert attributes["threshold_close"] == DEFAULT_THRESHOLD_CLOSE

    hass.config_entries.async_update_entry(entry, options={
        CONF_STORAGE_DIR: str(tmp_path),
        CONF_THRESHOLD_OPEN: 0.85,
        CONF_THRESHOLD_CLOSE: 0.25,
    })
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    # The entities come back with the stored sample (AC6.4) and the
    # new thresholds (AC6.3).
    attributes = hass.states.get(binary_id).attributes
    assert attributes["threshold_open"] == 0.85
    assert attributes["threshold_close"] == 0.25
    assert hass.states.get(binary_id).state in ("on", "off")
