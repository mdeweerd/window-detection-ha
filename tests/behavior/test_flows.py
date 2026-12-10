"""Behaviour tests for the config and options flows (FR-6 AC6.1).

These exercise the real Home Assistant flow machinery (form, errors,
entry creation) through ``pytest-homeassistant-custom-component``
instead of stubbing it: they pin down the schemas, the
``binary_sensor.`` window-sensor rule, the threshold and retention
validation, and the options flow writing to ``entry.options``.
"""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.data_entry_flow import InvalidData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.open_window_detection.config_flow import (
    _window_sensor_valid,
)
from custom_components.open_window_detection.const import (
    CONF_HUMIDITY_SENSOR,
    CONF_HUMIDITY_SENSITIVITY,
    CONF_INDOOR_SENSOR,
    CONF_MIN_EVENT_INTERVAL,
    CONF_ML_ENABLED,
    CONF_ML_MIN_SAMPLES,
    CONF_ML_RETRAIN_HOURS,
    CONF_OUTDOOR_SENSOR,
    CONF_PREDICTOR,
    CONF_RETENTION_DAYS,
    CONF_SCAN_INTERVAL,
    CONF_STORAGE_DIR,
    CONF_THRESHOLD_CLOSE,
    CONF_THRESHOLD_OPEN,
    CONF_WINDOW_SENSOR,
    DOMAIN,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Make the loader scan this repo's custom_components dir.

    Without the inner fixture the loader cache keeps its seeded
    empty dict and the integration is never discovered.
    """
    yield


def _get(result: Any, name: str) -> Any:
    """Read a flow result field.

    Home Assistant has shipped flow results both as dicts and as
    dataclasses across versions; accept either shape.
    """
    if isinstance(result, dict):
        return result[name]
    return getattr(result, name)


async def _start(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert _get(result, "type") is FlowResultType.FORM
    assert _get(result, "step_id") == "user"
    return _get(result, "flow_id")


async def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data={
            CONF_INDOOR_SENSOR: "sensor.living_indoor",
            CONF_OUTDOOR_SENSOR: "sensor.outdoor",
        },
    )
    entry.add_to_hass(hass)
    return entry


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    """A full user submission creates the entry with the sensors."""
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id,
        user_input={
            "name": "Living room",
            CONF_INDOOR_SENSOR: "sensor.living_indoor",
            CONF_OUTDOOR_SENSOR: "sensor.outdoor",
            CONF_HUMIDITY_SENSOR: "sensor.living_humidity",
            CONF_WINDOW_SENSOR: "binary_sensor.living_window",
        },
    )
    await hass.async_block_till_done()
    assert _get(result, "type") is FlowResultType.CREATE_ENTRY
    entry = _get(result, "result")
    assert entry.domain == DOMAIN
    assert entry.title == "Living room"
    assert entry.data == {
        CONF_INDOOR_SENSOR: "sensor.living_indoor",
        CONF_OUTDOOR_SENSOR: "sensor.outdoor",
        CONF_HUMIDITY_SENSOR: "sensor.living_humidity",
        CONF_WINDOW_SENSOR: "binary_sensor.living_window",
    }


async def test_user_flow_window_sensor_optional(hass: HomeAssistant) -> None:
    """Omitting both optional sensors still creates the entry."""
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id,
        user_input={
            "name": "Bedroom",
            CONF_INDOOR_SENSOR: "sensor.bedroom_indoor",
            CONF_OUTDOOR_SENSOR: "sensor.outdoor",
        },
    )
    await hass.async_block_till_done()
    assert _get(result, "type") is FlowResultType.CREATE_ENTRY
    entry = _get(result, "result")
    assert entry.title == "Bedroom"
    assert CONF_WINDOW_SENSOR not in entry.data
    assert CONF_HUMIDITY_SENSOR not in entry.data


async def test_user_flow_rejects_non_binary_window_sensor(
    hass: HomeAssistant,
) -> None:
    """A window sensor outside binary_sensor is refused.

    The EntitySelector raises InvalidData at the flow-manager level
    before the step runs; the flow's own prefix guard is the second
    line of defense and is checked directly here.
    """
    flow_id = await _start(hass)
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(
            flow_id,
            user_input={
                "name": "Living room",
                CONF_INDOOR_SENSOR: "sensor.living_indoor",
                CONF_OUTDOOR_SENSOR: "sensor.outdoor",
                CONF_WINDOW_SENSOR: "sensor.living_window",
            },
        )
    assert not _window_sensor_valid("sensor.living_window")
    assert _window_sensor_valid("binary_sensor.living_window")
    assert _window_sensor_valid(None)
    assert _window_sensor_valid("")


_FULL_OPTIONS = {
    CONF_PREDICTOR: "indoor",
    CONF_HUMIDITY_SENSITIVITY: 0.25,
    CONF_THRESHOLD_OPEN: 0.7,
    CONF_THRESHOLD_CLOSE: 0.3,
    CONF_SCAN_INTERVAL: 120,
    CONF_MIN_EVENT_INTERVAL: 30,
    CONF_STORAGE_DIR: "",
    CONF_RETENTION_DAYS: 7,
    CONF_ML_ENABLED: True,
    CONF_ML_MIN_SAMPLES: 100,
    CONF_ML_RETRAIN_HOURS: 12,
}


async def _options_form(hass: HomeAssistant) -> tuple[Any, str]:
    entry = await _entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert _get(result, "type") is FlowResultType.FORM
    assert _get(result, "step_id") == "init"
    return entry, _get(result, "flow_id")


async def test_options_flow_updates_options(hass: HomeAssistant) -> None:
    """A full options submission lands in entry.options."""
    entry, flow_id = await _options_form(hass)
    result = await hass.config_entries.options.async_configure(
        flow_id, user_input=dict(_FULL_OPTIONS)
    )
    await hass.async_block_till_done()
    assert _get(result, "type") is FlowResultType.CREATE_ENTRY
    assert entry.options == _FULL_OPTIONS


async def test_options_flow_rejects_inverted_thresholds(
    hass: HomeAssistant,
) -> None:
    """threshold_open <= threshold_close is enforced on submit."""
    entry, flow_id = await _options_form(hass)
    inverted = dict(_FULL_OPTIONS)
    inverted[CONF_THRESHOLD_OPEN] = 0.4
    inverted[CONF_THRESHOLD_CLOSE] = 0.5
    result = await hass.config_entries.options.async_configure(
        flow_id, user_input=inverted
    )
    assert _get(result, "type") is FlowResultType.FORM
    assert _get(result, "step_id") == "init"
    assert _get(result, "errors") == {CONF_THRESHOLD_OPEN: "thresholds"}
    assert entry.options == {}


async def test_options_flow_rejects_negative_retention(
    hass: HomeAssistant,
) -> None:
    """A negative retention_days bounces with an error."""
    entry, flow_id = await _options_form(hass)
    negative = dict(_FULL_OPTIONS)
    negative[CONF_RETENTION_DAYS] = -1
    result = await hass.config_entries.options.async_configure(
        flow_id, user_input=negative
    )
    assert _get(result, "type") is FlowResultType.FORM
    assert _get(result, "step_id") == "init"
    assert _get(result, "errors") == {CONF_RETENTION_DAYS: "retention"}
    assert entry.options == {}
