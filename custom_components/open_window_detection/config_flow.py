"""Config flow and options flow (FR-6 AC6.1)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .algorithm import PREDICTORS
from .const import (
    CONF_HUMIDITY_SENSOR,
    CONF_HUMIDITY_SENSITIVITY,
    CONF_INDOOR_SENSOR,
    CONF_ML_ENABLED,
    CONF_ML_MIN_SAMPLES,
    CONF_ML_RETRAIN_HOURS,
    CONF_MIN_EVENT_INTERVAL,
    CONF_OUTDOOR_SENSOR,
    CONF_PREDICTOR,
    CONF_RETENTION_DAYS,
    CONF_SCAN_INTERVAL,
    CONF_STORAGE_DIR,
    CONF_THRESHOLD_CLOSE,
    CONF_THRESHOLD_OPEN,
    CONF_WINDOW_SENSOR,
    DEFAULT_HUMIDITY_SENSITIVITY,
    DEFAULT_ML_MIN_SAMPLES,
    DEFAULT_ML_RETRAIN_HOURS,
    DEFAULT_MIN_EVENT_INTERVAL,
    DEFAULT_PREDICTOR,
    DEFAULT_RETENTION_DAYS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_THRESHOLD_CLOSE,
    DEFAULT_THRESHOLD_OPEN,
    DOMAIN,
)


def _entity_selector(domain: str) -> selector.EntitySelector:
    return selector.EntitySelector(
        selector.EntitySelectorConfig(domain=domain))


STEP_USER_SCHEMA = vol.Schema({
    vol.Required("name", default="Open window"): str,
    vol.Required(CONF_INDOOR_SENSOR): _entity_selector("sensor"),
    vol.Required(CONF_OUTDOOR_SENSOR): _entity_selector("sensor"),
    vol.Optional(CONF_HUMIDITY_SENSOR): _entity_selector("sensor"),
    vol.Optional(CONF_WINDOW_SENSOR): _entity_selector(
        "binary_sensor"),
})


def _window_sensor_valid(value: Any) -> bool:
    """An empty window sensor is allowed; a value must be a binary
    sensor entity id."""
    if not value:
        return True
    return isinstance(value, str) and value.startswith("binary_sensor.")


class OpenWindowDetectionFlow(ConfigFlow, domain=DOMAIN):
    """Config flow: one entry per room (AC6.1)."""

    VERSION = 1

    async def async_step_user(
            self, user_input: dict | None = None
    ) -> ConfigFlowResult:
        errors: dict = {}
        if user_input is not None:
            if _window_sensor_valid(user_input.get(CONF_WINDOW_SENSOR)):
                name = user_input.pop("name")
                return self.async_create_entry(
                    title=name, data=user_input)
            errors[CONF_WINDOW_SENSOR] = "invalid_entity"
        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_SCHEMA,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return OpenWindowDetectionOptionsFlow()


class OpenWindowDetectionOptionsFlow(OptionsFlow):
    """Options flow: predictor, thresholds, storage, ML (AC6.1)."""

    async def async_step_init(
            self, user_input: dict | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            if float(user_input[CONF_THRESHOLD_OPEN]) <= float(
                    user_input[CONF_THRESHOLD_CLOSE]):
                return self.async_show_form(
                    step_id="init",
                    data_schema=self._schema(user_input),
                    errors={CONF_THRESHOLD_OPEN: "thresholds"},
                )
            if int(user_input[CONF_RETENTION_DAYS]) < 0:
                return self.async_show_form(
                    step_id="init",
                    data_schema=self._schema(user_input),
                    errors={CONF_RETENTION_DAYS: "retention"},
                )
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self._schema(self.config_entry.options),
            errors={},
        )

    def _schema(self, current: dict) -> vol.Schema:
        def value(key: str, default):
            return current.get(key, default)

        return vol.Schema({
            vol.Optional(
                CONF_PREDICTOR,
                default=value(CONF_PREDICTOR, DEFAULT_PREDICTOR),
            ): vol.In(PREDICTORS),
            vol.Optional(
                CONF_HUMIDITY_SENSITIVITY,
                default=value(
                    CONF_HUMIDITY_SENSITIVITY,
                    DEFAULT_HUMIDITY_SENSITIVITY),
            ): vol.Coerce(float),
            vol.Optional(
                CONF_THRESHOLD_OPEN,
                default=value(
                    CONF_THRESHOLD_OPEN, DEFAULT_THRESHOLD_OPEN),
            ): vol.Coerce(float),
            vol.Optional(
                CONF_THRESHOLD_CLOSE,
                default=value(
                    CONF_THRESHOLD_CLOSE, DEFAULT_THRESHOLD_CLOSE),
            ): vol.Coerce(float),
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=value(
                    CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): vol.Coerce(int),
            vol.Optional(
                CONF_MIN_EVENT_INTERVAL,
                default=value(
                    CONF_MIN_EVENT_INTERVAL,
                    DEFAULT_MIN_EVENT_INTERVAL),
            ): vol.Coerce(int),
            vol.Optional(
                CONF_STORAGE_DIR,
                default="",
                description={"suggested_value": current.get(
                    CONF_STORAGE_DIR, "")},
            ): str,
            vol.Optional(
                CONF_RETENTION_DAYS,
                default=value(
                    CONF_RETENTION_DAYS, DEFAULT_RETENTION_DAYS),
            ): vol.Coerce(int),
            vol.Optional(
                CONF_ML_ENABLED,
                default=value(CONF_ML_ENABLED, False),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_ML_MIN_SAMPLES,
                default=value(
                    CONF_ML_MIN_SAMPLES, DEFAULT_ML_MIN_SAMPLES),
            ): vol.Coerce(int),
            vol.Optional(
                CONF_ML_RETRAIN_HOURS,
                default=value(
                    CONF_ML_RETRAIN_HOURS, DEFAULT_ML_RETRAIN_HOURS),
            ): vol.Coerce(int),
        })
