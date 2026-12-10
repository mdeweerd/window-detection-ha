"""Sensors: probabilities, diagnostics and agreement metrics (FR-1
AC1.2/AC1.4, FR-2 AC2.1, FR-3 AC3.4)."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import Coordinator
from .const import (
    CONF_WINDOW_SENSOR,
    UID_AGREEMENT,
    UID_PROBABILITY,
    UID_PROBABILITY_ML,
)


class _CoordinatorEntity(SensorEntity):
    """Common plumbing: listener registration and state refresh."""

    def __init__(self, coordinator: Coordinator, suffix: str,
                 name: str) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_{suffix}")
        self._attr_name = f"{coordinator.entry.title} {name}"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.coordinator.async_add_listener(
                self._async_update))
        await self._async_update()

    async def _async_update(self) -> None:
        print(f"OWD-DIAG sensor update {self._attr_name}")
        self._apply()
        self.async_write_ha_state()
        print(f"OWD-DIAG sensor written {self._attr_name} "
              f"available={self._attr_available} "
              f"value={self._attr_native_value}")

    def _apply(self) -> None:
        raise NotImplementedError


class ProbabilitySensor(_CoordinatorEntity):
    """Algorithm window-open probability, 0-100% (FR-1 AC1.2)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def _apply(self) -> None:
        state = self.coordinator.state
        if state is None or state.sample is None:
            self._attr_available = False
            return
        self._attr_available = True
        self._attr_native_value = round(
            state.sample.p_algo * 100.0, 2)


class MlProbabilitySensor(_CoordinatorEntity):
    """Model window-open probability, 0-100% (FR-3 AC3.4)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def _apply(self) -> None:
        state = self.coordinator.state
        if state is None or not state.ml_available \
                or state.sample is None:
            self._attr_available = False
            return
        self._attr_available = True
        self._attr_native_value = round(
            (state.ml_probability or 0.0) * 100.0, 2)


class ComfortTemperatureSensor(_CoordinatorEntity):
    """Comfort temperature Tc (FR-1 AC1.4)."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def _apply(self) -> None:
        state = self.coordinator.state
        if state is None or state.sample is None:
            self._attr_available = False
            return
        self._attr_available = True
        self._attr_native_value = round(state.sample.tcomf, 2)


class RunningMeanSensor(_CoordinatorEntity):
    """Running mean of the outdoor temperature Trm (FR-1 AC1.4)."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def _apply(self) -> None:
        state = self.coordinator.state
        if state is None or state.sample is None:
            self._attr_available = False
            return
        self._attr_available = True
        self._attr_native_value = round(state.sample.trm, 2)


class AgreementSensor(_CoordinatorEntity):
    """Algorithm accuracy vs the measured window sensor over the last
    24 h (FR-2 AC2.1)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def _apply(self) -> None:
        state = self.coordinator.state
        if state is None or not state.algo_metrics:
            self._attr_available = False
            return
        self._attr_available = True
        accuracy = state.algo_metrics.get("accuracy")
        self._attr_native_value = round(
            accuracy * 100.0, 2) if accuracy is not None else None

    @property
    def extra_state_attributes(self):
        state = self.coordinator.state
        if state is None:
            return {}
        return {
            "algorithm_24h": state.algo_metrics,
            "ml_24h": state.ml_metrics,
        }


async def async_setup_entry(
        hass: HomeAssistant, entry: ConfigEntry,
        async_add_entities: AddEntitiesCallback) -> None:
    coordinator: Coordinator = entry.runtime_data
    entities = [
        ProbabilitySensor(coordinator, UID_PROBABILITY,
                          "algorithm probability"),
        ComfortTemperatureSensor(coordinator, "comfort",
                                 "comfort temperature"),
        RunningMeanSensor(coordinator, "trm", "running mean"),
    ]
    has_window = entry.options.get(
        CONF_WINDOW_SENSOR, entry.data.get(CONF_WINDOW_SENSOR))
    if has_window:
        entities.append(AgreementSensor(
            coordinator, UID_AGREEMENT, "agreement"))
        entities.append(MlProbabilitySensor(
            coordinator, UID_PROBABILITY_ML, "ml probability"))
    async_add_entities(entities)
