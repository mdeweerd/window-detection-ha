"""Behaviour tests for the domain services (FR-7).

These run the real service registry through
``pytest-homeassistant-custom-component``: the lovelace_config
response, the export_csv happy path and its path validation
(NFR-4), the delete_data confirmation rule, and retrain_ml.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.open_window_detection.const import (
    CONF_INDOOR_SENSOR,
    CONF_OUTDOOR_SENSOR,
    CONF_STORAGE_DIR,
    DOMAIN,
)

INDOOR = "sensor.test_indoor"
OUTDOOR = "sensor.test_outdoor"
WINDOW = "binary_sensor.test_window"
PREFIX = "living_room"  # object ids derived from the entry title

YAML_ENTITIES = (
    f"binary_sensor.{PREFIX}_algorithm",
    f"sensor.{PREFIX}_algorithm_probability",
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Make the loader scan this repo's custom_components dir."""
    yield


def _entry(name: str, window: bool = False) -> MockConfigEntry:
    data = {
        CONF_INDOOR_SENSOR: INDOOR,
        CONF_OUTDOOR_SENSOR: OUTDOOR,
    }
    if window:
        data["window_sensor"] = WINDOW
    return MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data=data,
        options={CONF_STORAGE_DIR: f"owd_svc_{name}"},
    )


async def _setup(hass: HomeAssistant, entry: MockConfigEntry,
                  caplog) -> None:
    """Set up the entry and produce exactly one stored sample."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id), (
        f"entry setup failed; state={entry.state}; "
        f"recent log:\n{caplog.text[-1500:]}")
    await hass.async_block_till_done()
    hass.states.async_set(OUTDOOR, "12.0")
    hass.states.async_set(INDOOR, "25.0")
    await hass.async_block_till_done()


async def _unload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def _coordinator(hass: HomeAssistant, entry: MockConfigEntry):
    return hass.data[DOMAIN]["coordinators"][entry.entry_id]


async def _call(hass: HomeAssistant, service: str, data: dict):
    return await hass.services.async_call(
        DOMAIN, service, data, blocking=True, return_response=True)


async def test_lovelace_config_lists_entities(hass: HomeAssistant, caplog) -> None:
    """AC7.2: the response carries the dashboard yaml built from the
    registry entity ids; omitting the entry id auto-selects the only
    configured entry."""
    entry = _entry("lovelace")
    await _setup(hass, entry, caplog)

    response = await _call(hass, "lovelace_config", {})
    assert set(YAML_ENTITIES) <= set(response["yaml"].split())

    await _unload(hass, entry)


async def test_lovelace_config_unknown_entry(hass: HomeAssistant, caplog) -> None:
    """An unknown config_entry_id is refused."""
    entry = _entry("lovelace_unknown")
    await _setup(hass, entry, caplog)

    with pytest.raises(HomeAssistantError):
        await _call(hass, "lovelace_config", {"config_entry_id": "nope"})

    await _unload(hass, entry)


async def test_export_csv(hass: HomeAssistant, caplog) -> None:
    """AC7.2: a relative path lands under the config directory and the
    response reports the row count."""
    entry = _entry("export")
    await _setup(hass, entry, caplog)

    response = await _call(
        hass, "export_csv", {"path": "owd_svc_export.csv"})
    rows = int(response["rows"])
    assert rows == 1
    target = Path(response["path"])
    base = Path(hass.config.config_dir).resolve()
    assert base in target.resolve().parents
    assert target.exists()
    with open(target, encoding="utf-8") as handle:
        assert len(handle.readlines()) == rows + 1  # header + rows

    await _unload(hass, entry)


async def test_export_csv_refuses_paths_outside_config(
        hass: HomeAssistant, caplog) -> None:
    """NFR-4: absolute and traversing paths outside the config
    directory are refused."""
    entry = _entry("export_refuse")
    await _setup(hass, entry, caplog)

    with pytest.raises(HomeAssistantError):
        await _call(hass, "export_csv", {"path": "/tmp/owd_escape.csv"})

    traversal = os.path.join(
        hass.config.config_dir, "..", "owd_escape.csv")
    with pytest.raises(HomeAssistantError):
        await _call(hass, "export_csv", {"path": traversal})

    await _unload(hass, entry)


async def test_delete_data_requires_confirm(hass: HomeAssistant, caplog) -> None:
    """AC7.2/AC5.4: delete_data without confirm is refused; with
    confirm the history is wiped."""
    entry = _entry("delete")
    await _setup(hass, entry, caplog)
    coordinator = _coordinator(hass, entry)
    assert await hass.async_add_executor_job(
        coordinator.store.sample_count) == 1

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, "delete_data", {"confirm": False}, blocking=True)

    await hass.services.async_call(
        DOMAIN, "delete_data", {"confirm": True}, blocking=True)
    await hass.async_block_till_done()
    assert await hass.async_add_executor_job(
        coordinator.store.sample_count) == 0

    await _unload(hass, entry)


async def test_retrain_ml_without_window_sensor(hass: HomeAssistant, caplog) -> None:
    """retrain_ml answers (not trained) when no window sensor is
    configured; the service is callable without a response."""
    entry = _entry("retrain")
    await _setup(hass, entry, caplog)

    await hass.services.async_call(
        DOMAIN, "retrain_ml", {}, blocking=True)
    await hass.async_block_till_done()
    coordinator = _coordinator(hass, entry)
    assert coordinator.model is None
    assert await hass.async_add_executor_job(
        coordinator.store.active_model) is None

    await _unload(hass, entry)
