"""Regression tests for issue #15 (FR-7, AC7.2).

Home Assistant 2026.12 loads services.yaml when the action UI asks
for service descriptions; before PR #18 the integration registered
five services but shipped no services.yaml, so every lookup logged
"Failed to load services.yaml for integration:
open_window_detection" and the services stayed undescribed.

These tests call the same loader as the action UI
(homeassistant.helpers.service.async_get_all_descriptions) against
a loaded config entry and assert the descriptions arrived from the
shipped file.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.service import async_get_all_descriptions
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.open_window_detection.const import (
    CONF_INDOOR_SENSOR,
    CONF_OUTDOOR_SENSOR,
    CONF_STORAGE_DIR,
    DOMAIN,
)

ALL_SERVICES = (
    "lovelace_config",
    "export_csv",
    "delete_data",
    "retrain_ml",
    "suggest_calibration",
)

ENTRY_DATA = {
    CONF_INDOOR_SENSOR: "sensor.living_indoor",
    CONF_OUTDOOR_SENSOR: "sensor.outdoor",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Make the loader scan this repo's custom_components dir."""
    yield


async def test_service_descriptions_load_from_services_yaml(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """Issue #15: all five registered services must be described.

    Removing or emptying services.yaml must fail this test: the
    descriptions then come back without name and description, which
    is exactly the state HA 2026.12 reported as a load failure.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data=ENTRY_DATA,
        options={CONF_STORAGE_DIR: str(tmp_path)},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    descriptions = await async_get_all_descriptions(hass)
    domain_descriptions = descriptions.get(DOMAIN, {})

    assert set(domain_descriptions) == set(ALL_SERVICES)
    for service in ALL_SERVICES:
        spec = domain_descriptions[service]
        assert spec.get("name"), f"{service} has no name"
        assert spec.get("description"), f"{service} has no description"
        assert "fields" in spec


async def test_the_descriptions_match_the_registered_services(
        hass: HomeAssistant, tmp_path: Path) -> None:
    """The described set cannot drift from the registered set: every
    registered service is described and no description names an
    unregistered service."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living room",
        data=ENTRY_DATA,
        options={CONF_STORAGE_DIR: str(tmp_path)},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    registered = set(hass.services.async_services()[DOMAIN])
    assert registered == set(ALL_SERVICES)
