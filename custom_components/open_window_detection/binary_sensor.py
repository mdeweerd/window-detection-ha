"""Binary sensors: algorithm and ML window-state predictions (FR-1,
FR-3)."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import Coordinator
from .const import (
    CONF_THRESHOLD_CLOSE,
    CONF_THRESHOLD_OPEN,
    CONF_WINDOW_SENSOR,
    DEFAULT_THRESHOLD_CLOSE,
    DEFAULT_THRESHOLD_OPEN,
    UID_ALGORITHM,
    UID_ML,
)


class AlgorithmWindowBinary(BinarySensorEntity):
    """Window open as predicted by the Rijal algorithm (FR-1 AC1.1)."""

    _attr_device_class = BinarySensorDeviceClass.WINDOW

    def __init__(self, coordinator: Coordinator) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_{UID_ALGORITHM}")
        self._attr_name = f"{coordinator.entry.title} algorithm"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.coordinator.async_add_listener(
                self._async_update))
        await self._async_update()

    async def _async_update(self) -> None:
        state = self.coordinator.state
        print(f"OWD-DIAG algo-binary update sample={state.sample if state is None else state.sample}")
        if state is None or state.sample is None:
            print("OWD-DIAG algo-binary skip")
            return
        self._attr_is_on = state.sample.algo_open
        self._attr_available = state.sample.algo_open is not None
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self):
        state = self.coordinator.state
        if state is None:
            return {}
        attributes = {
            "probability": state.sample.p_algo
            if state.sample else None,
            "predictor": self.coordinator.cfg(
                "predictor", "comfort_departure"),
            "threshold_open": self.coordinator.cfg(
                CONF_THRESHOLD_OPEN, DEFAULT_THRESHOLD_OPEN),
            "threshold_close": self.coordinator.cfg(
                CONF_THRESHOLD_CLOSE, DEFAULT_THRESHOLD_CLOSE),
        }
        attributes.update(state.algo_metrics)
        return attributes


class MlWindowBinary(BinarySensorEntity):
    """Window open as predicted by the trained model (FR-3 AC3.4)."""

    _attr_device_class = BinarySensorDeviceClass.WINDOW

    def __init__(self, coordinator: Coordinator) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{UID_ML}"
        self._attr_name = f"{coordinator.entry.title} ml"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.coordinator.async_add_listener(
                self._async_update))
        await self._async_update()

    async def _async_update(self) -> None:
        state = self.coordinator.state
        print("OWD-DIAG ml-binary update")
        if state is None:
            return
        self._attr_available = state.ml_available and \
            state.sample is not None
        if state.ml_available and state.sample is not None:
            self._attr_is_on = state.sample.ml_open
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self):
        state = self.coordinator.state
        if state is None:
            return {}
        attributes = dict(state.ml_metrics)
        if not state.ml_available:
            attributes["reason"] = state.ml_reason
        return attributes


async def async_setup_entry(
        hass: HomeAssistant, entry: ConfigEntry,
        async_add_entities: AddEntitiesCallback) -> None:
    coordinator: Coordinator = entry.runtime_data
    entities = [AlgorithmWindowBinary(coordinator)]
    if entry.options.get(
            CONF_WINDOW_SENSOR, entry.data.get(CONF_WINDOW_SENSOR)):
        entities.append(MlWindowBinary(coordinator))
    async_add_entities(entities)
