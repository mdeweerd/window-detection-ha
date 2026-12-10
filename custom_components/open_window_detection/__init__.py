"""Open Window Detection integration (docs/SPECIFICATION.md, FR-6).

Thin adapter layer: all computation lives in the framework-free
modules (NFR-1). This module wires the Home Assistant runtime:
coordinator (event-driven updates, throttling), storage, the ML
training cadence and the domain services (FR-7).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from typing import Optional

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_registry import async_get as er_async_get
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)

from . import calibration as calibration_lib
from . import ml as ml_lib
from .algorithm import Hysteresis, RunningMean, evaluate
from .comparison import confusion, metrics
from .const import (
    AGGREGATION_WINDOW_H,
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
    DEFAULT_MIN_EVENT_INTERVAL,
    DEFAULT_ML_MIN_SAMPLES,
    DEFAULT_ML_RETRAIN_HOURS,
    DEFAULT_PREDICTOR,
    DEFAULT_RETENTION_DAYS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_THRESHOLD_CLOSE,
    DEFAULT_THRESHOLD_OPEN,
    DOMAIN,
    HISTORY_FILENAME,
    MAX_HUMIDITY,
    MAX_TEMPERATURE,
    MIN_HUMIDITY,
    MIN_TEMPERATURE,
    STORAGE_SUBDIR,
    UID_ALGORITHM,
    UID_ML,
    UID_PROBABILITY,
    UID_PROBABILITY_ML,
)
from .lovelace import dashboard_yaml
from .models import Sample
from .storage import HistoryStore

PLATFORMS = ("binary_sensor", "sensor")

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_LOVELACE_CONFIG = "lovelace_config"
SERVICE_EXPORT_CSV = "export_csv"
SERVICE_DELETE_DATA = "delete_data"
SERVICE_RETRAIN_ML = "retrain_ml"
SERVICE_SUGGEST_CALIBRATION = "suggest_calibration"

ENTRY_ID = "config_entry_id"


@dataclass
class RuntimeState:
    """Values the entities read after each update (FR-6 AC6.4)."""

    sample: Optional[Sample]
    ml_probability: Optional[float]
    ml_available: bool
    ml_reason: Optional[str]
    algo_metrics: dict
    ml_metrics: dict


class Coordinator:
    """Event-driven computation core (FR-6 AC6.3, AC6.4)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.unsubs = []
        self.listeners: list = []
        self.state: Optional[RuntimeState] = None
        self.running_mean = RunningMean()
        self.algo_hysteresis = self._hysteresis()
        self.ml_hysteresis = self._hysteresis()
        self.model = None
        self.humidity_mean = 50.0
        self.store: Optional[HistoryStore] = None
        self._last_update = 0.0
        self._last_sample: Optional[Sample] = None

    # -- config helpers ---------------------------------------------

    def cfg(self, key: str, default=None):
        return self.entry.options.get(
            key, self.entry.data.get(key, default))

    def _hysteresis(self) -> Hysteresis:
        """Hysteresis honouring the threshold options (FR-1)."""
        return Hysteresis(
            open_at=float(self.cfg(
                CONF_THRESHOLD_OPEN, DEFAULT_THRESHOLD_OPEN)),
            close_at=float(self.cfg(
                CONF_THRESHOLD_CLOSE, DEFAULT_THRESHOLD_CLOSE)))

    @property
    def storage_path(self) -> Path:
        """User-selectable storage location (FR-5 AC5.1)."""
        configured = self.cfg(CONF_STORAGE_DIR)
        base = Path(self.hass.config.config_dir)
        directory = Path(configured) if configured else base / STORAGE_SUBDIR
        if not directory.is_absolute():
            directory = base / directory
        return directory / HISTORY_FILENAME

    # -- lifecycle ---------------------------------------------------

    async def async_setup(self) -> None:
        """Open the store, restore the running mean and last sample."""
        path = self.storage_path
        try:
            self.store = await self.hass.async_add_executor_job(
                HistoryStore, path)
        except Exception as err:  # pragma: no cover - disk level
            raise ConfigEntryNotReady(
                f"cannot open history database {path}: {err}") from err
        rm_state = await self.hass.async_add_executor_job(
            self.store.get_json, "running_mean")
        self.running_mean = RunningMean.from_state(rm_state)
        active = await self.hass.async_add_executor_job(
            self.store.active_model)
        if active:
            self._load_model(active)
        self._last_sample = await self.hass.async_add_executor_job(
            self.store.last_sample)
        if self._last_sample is not None:
            # Continue the hysteresis decisions from the restored
            # sample instead of dropping to undecided (AC6.4).
            if self._last_sample.algo_open is not None:
                self.algo_hysteresis.state = self._last_sample.algo_open
            if self._last_sample.ml_open is not None:
                self.ml_hysteresis.state = self._last_sample.ml_open

        tracked = [
            self.cfg(key) for key in (
                CONF_INDOOR_SENSOR, CONF_OUTDOOR_SENSOR,
                CONF_HUMIDITY_SENSOR, CONF_WINDOW_SENSOR)
            if self.cfg(key)]
        if tracked:
            self.unsubs.append(async_track_state_change_event(
                self.hass, tracked, self._on_state_change))
        self.unsubs.append(async_track_time_interval(
            self.hass, self._async_periodic,
            timedelta(seconds=int(self.cfg(
                CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)))))
        if self.cfg(CONF_ML_ENABLED, False) \
                and self.cfg(CONF_WINDOW_SENSOR):
            self.unsubs.append(async_track_time_interval(
                self.hass, self._async_retrain,
                timedelta(hours=int(self.cfg(
                    CONF_ML_RETRAIN_HOURS, DEFAULT_ML_RETRAIN_HOURS)))))
        await self._async_refresh_metrics()
        self._notify()

    async def async_teardown(self) -> None:
        for unsub in self.unsubs:
            unsub()
        self.unsubs = []
        self.listeners = []
        store = self.store
        self.store = None
        if store is not None:
            await self.hass.async_add_executor_job(store.close)

    # -- entity plumbing ----------------------------------------------

    def async_add_listener(self, update) -> None:
        if update not in self.listeners:
            self.listeners.append(update)

    def async_remove_listener(self, update) -> None:
        if update in self.listeners:
            self.listeners.remove(update)

    def _notify(self) -> None:
        for listener in list(self.listeners):
            self.hass.async_create_task(listener())

    # -- update path ----------------------------------------------------

    @staticmethod
    def _number(state, low: float, high: float) -> Optional[float]:
        """Validate a source state as a finite number in physical
        bounds (NFR-4); anything else is None (AC7.3)."""
        if state is None:
            return None
        try:
            value = float(state.state)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(value) or value < low or value > high:
            return None
        return value

    def _read_sources(self):
        states = self.hass.states
        indoor_state = states.get(self.cfg(CONF_INDOOR_SENSOR))
        indoor = self._number(
            indoor_state, MIN_TEMPERATURE, MAX_TEMPERATURE)
        outdoor = None
        outdoor_state = states.get(self.cfg(CONF_OUTDOOR_SENSOR)) \
            if self.cfg(CONF_OUTDOOR_SENSOR) else None
        if outdoor_state is not None:
            outdoor = self._number(
                outdoor_state, MIN_TEMPERATURE, MAX_TEMPERATURE)
        humidity = None
        humidity_state = states.get(self.cfg(CONF_HUMIDITY_SENSOR)) \
            if self.cfg(CONF_HUMIDITY_SENSOR) else None
        if humidity_state is not None:
            humidity = self._number(
                humidity_state, MIN_HUMIDITY, MAX_HUMIDITY)
        ref_open = None
        window_state = states.get(self.cfg(CONF_WINDOW_SENSOR)) \
            if self.cfg(CONF_WINDOW_SENSOR) else None
        if window_state is not None:
            ref_open = window_state.state == STATE_ON
        return indoor, outdoor, humidity, ref_open

    async def _on_state_change(self, event) -> None:
        now = self.hass.loop.time()
        minimum = float(self.cfg(
            CONF_MIN_EVENT_INTERVAL, DEFAULT_MIN_EVENT_INTERVAL))
        if (now - self._last_update) < minimum:
            return
        await self._async_tick()

    async def _async_periodic(self, now) -> None:
        await self._async_tick()
        await self._async_refresh_metrics()
        self._notify()

    async def _async_tick(self) -> None:
        """Read the sources, evaluate, store, publish (AC6.3)."""
        indoor, outdoor, humidity, ref_open = self._read_sources()
        if indoor is None:
            return
        if self.cfg(CONF_PREDICTOR, DEFAULT_PREDICTOR) != "indoor" \
                and outdoor is None:
            return
        self._last_update = self.hass.loop.time()
        ts = int(time.time())
        self.running_mean.update(outdoor, ts)
        result = evaluate(
            indoor, outdoor, self.running_mean,
            self.cfg(CONF_PREDICTOR, DEFAULT_PREDICTOR),
            humidity=humidity,
            humidity_sensitivity=self.cfg(
                CONF_HUMIDITY_SENSITIVITY,
                DEFAULT_HUMIDITY_SENSITIVITY))
        algo_open = self.algo_hysteresis.update(result.probability)
        probability_ml = None
        ml_open = None
        if self.model is not None:
            probe = Sample(
                ts=ts, indoor=indoor, outdoor=outdoor,
                trm=result.trm, tcomf=result.tcomf,
                p_algo=result.probability)
            probability_ml = ml_lib.predict_proba(
                self.model, probe, self.humidity_mean)
            ml_open = self.ml_hysteresis.update(probability_ml)
        sample = Sample(
            ts=ts, indoor=indoor, outdoor=outdoor, humidity=humidity,
            trm=result.trm, tcomf=result.tcomf,
            p_algo=result.probability, algo_open=algo_open,
            p_ml=probability_ml, ml_open=ml_open, ref_open=ref_open)
        self._last_sample = sample
        await self.hass.async_add_executor_job(
            self._store_sample, sample,
            int(self.cfg(CONF_RETENTION_DAYS, DEFAULT_RETENTION_DAYS)),
            ts)
        await self._async_refresh_metrics()
        self._notify()

    def _store_sample(self, sample: Sample, retention: int,
                      now: int) -> None:
        """Executor job: persist one sample, then prune if the user
        configured a positive retention (FR-5 AC5.2)."""
        assert self.store is not None
        self.store.add_sample(sample)
        self.store.prune(retention, now)

    async def _async_refresh_metrics(self) -> None:
        """Metrics vs the measured sensor over the last 24 h (FR-2)."""
        algo_metrics: dict = {}
        ml_metrics: dict = {}
        if self.cfg(CONF_WINDOW_SENSOR) and self._last_sample is not None:
            since = self._last_sample.ts - AGGREGATION_WINDOW_H * 3600
            history = await self.hass.async_add_executor_job(
                self.store.samples, since)
            algo_metrics = metrics(
                confusion(history, "algo_open")).as_dict()
            if self.model is not None:
                ml_metrics = metrics(
                    confusion(history, "ml_open")).as_dict()
        self.state = RuntimeState(
            sample=self._last_sample,
            ml_probability=self._last_sample.p_ml
            if self._last_sample else None,
            ml_available=self.model is not None,
            ml_reason=None if self.model else (
                "no trained model yet" if self.cfg(
                    CONF_ML_ENABLED, False)
                else "machine learning disabled"),
            algo_metrics=algo_metrics,
            ml_metrics=ml_metrics,
        )

    # -- ML --------------------------------------------------------------

    def _load_model(self, active: dict) -> None:
        self.model = ml_lib.model_from_storage(
            active["weights"], active["train_rows"],
            active["metrics"], active["created"])

    async def _async_retrain(self, now=None) -> Optional[dict]:
        """Train on the stored labelled history (FR-3 AC3.3).

        Returns a small report (trained/reason/train_rows) used by
        the retrain_ml service.
        """
        if not self.cfg(CONF_ML_ENABLED, False) \
                or not self.cfg(CONF_WINDOW_SENSOR):
            return {"trained": False,
                    "reason": "machine learning disabled or no window "
                              "sensor configured"}
        history = await self.hass.async_add_executor_job(
            self.store.samples)
        minimum = int(self.cfg(
            CONF_ML_MIN_SAMPLES, DEFAULT_ML_MIN_SAMPLES))
        try:
            model = await self.hass.async_add_executor_job(
                ml_lib.train, history, minimum)
        except ml_lib.NotTrainableError as err:
            await self._async_refresh_metrics()
            self._notify()
            return {"trained": False, "reason": err.reason}
        humidity_values = [s.humidity for s in history
                           if s.humidity is not None]
        if humidity_values:
            self.humidity_mean = sum(humidity_values) / len(
                humidity_values)
        labelled = [s for s in history if s.ref_open is not None]
        scored = [
            replace(s, ml_open=ml_lib.predict_proba(
                model, s, self.humidity_mean) >= 0.5)
            for s in labelled]
        model = model.with_created(
            time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()))
        model = replace(model, metrics=metrics(
            confusion(scored, "ml_open")).as_dict())
        await self.hass.async_add_executor_job(
            self._save_model, model)
        self._load_model({
            "weights": ml_lib.model_to_storage(model),
            "train_rows": model.train_rows,
            "metrics": model.metrics,
            "created": model.created,
        })
        await self._async_refresh_metrics()
        self._notify()
        return {"trained": True, "reason": None,
                "train_rows": model.train_rows}

    def _save_model(self, model) -> None:
        assert self.store is not None
        self.store.save_model(
            model.features, ml_lib.model_to_storage(model),
            model.train_rows, model.metrics, model.created)

    # -- graph / services (FR-4 AC4.2, FR-7) --------------------------

    def _entity_id(self, platform: str, suffix: str) -> Optional[str]:
        registry = er_async_get(self.hass)
        return registry.async_get_entity_id(
            platform, DOMAIN, f"{self.entry.entry_id}_{suffix}")

    def lovelace_yaml(self) -> str:
        """The three-source comparison graph for this entry (FR-4)."""
        name = self.entry.title
        return dashboard_yaml(
            name=name,
            measured=self.cfg(CONF_WINDOW_SENSOR),
            algorithm=self._entity_id("binary_sensor", UID_ALGORITHM),
            algo_probability=self._entity_id("sensor", UID_PROBABILITY),
            ml=self._entity_id("binary_sensor", UID_ML),
            ml_probability=self._entity_id("sensor", UID_PROBABILITY_ML),
        )


async def async_setup(hass: HomeAssistant, config) -> bool:
    """Register the domain services (FR-7 AC7.1)."""
    hass.data.setdefault(DOMAIN, {})

    def coordinator(call: ServiceCall) -> Coordinator:
        coordinators = hass.data[DOMAIN].get("coordinators", {})
        entry_id = call.data.get(ENTRY_ID)
        if entry_id is None and len(coordinators) == 1:
            entry_id = next(iter(coordinators))
        if entry_id not in coordinators:
            raise HomeAssistantError(
                "unknown or missing config_entry_id")
        return coordinators[entry_id]

    async def handle_lovelace(call: ServiceCall) -> dict:
        return {"yaml": coordinator(call).lovelace_yaml()}

    async def handle_export_csv(call: ServiceCall) -> dict:
        coord = coordinator(call)
        base = Path(hass.config.config_dir)
        target = Path(call.data["path"])
        if not target.is_absolute():
            target = base / target
        resolved = target.resolve()
        if base.resolve() not in resolved.parents \
                and resolved != base.resolve():
            raise HomeAssistantError(
                "the export path must stay under the Home Assistant "
                "config directory (NFR-4)")
        rows = await hass.async_add_executor_job(
            coord.store.export_csv, resolved)
        return {"rows": rows, "path": str(resolved)}

    async def handle_delete_data(call: ServiceCall) -> None:
        if call.data.get("confirm") is not True:
            raise HomeAssistantError(
                "delete_data requires confirm: true (FR-5 AC5.4)")
        coord = coordinator(call)
        await hass.async_add_executor_job(coord.store.delete_all_data)

    async def handle_retrain(call: ServiceCall) -> dict:
        report = await coordinator(call)._async_retrain()
        return report or {"trained": False, "reason": None}

    async def handle_suggest_calibration(call: ServiceCall) -> dict:
        coord = coordinator(call)
        if not coord.cfg(CONF_WINDOW_SENSOR):
            return {"suggestion": None, "reason": (
                "suggest_calibration needs a window sensor "
                "(FR-8 AC8.4)")}
        history = await hass.async_add_executor_job(
            coord.store.samples)
        try:
            suggestion = await hass.async_add_executor_job(
                calibration_lib.suggest, history)
        except calibration_lib.NotCalibratableError as err:
            return {"suggestion": None, "reason": err.reason}
        return {"suggestion": suggestion}

    hass.services.async_register(
        DOMAIN, SERVICE_LOVELACE_CONFIG, handle_lovelace,
        schema=vol.Schema({vol.Optional(ENTRY_ID): cv.string}),
        supports_response=SupportsResponse.ONLY)
    hass.services.async_register(
        DOMAIN, SERVICE_EXPORT_CSV, handle_export_csv,
        schema=vol.Schema({
            vol.Optional(ENTRY_ID): cv.string,
            vol.Required("path"): cv.string,
        }),
        supports_response=SupportsResponse.ONLY)
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_DATA, handle_delete_data,
        schema=vol.Schema({
            vol.Optional(ENTRY_ID): cv.string,
            vol.Required("confirm"): vol.Coerce(bool),
        }))
    hass.services.async_register(
        DOMAIN, SERVICE_RETRAIN_ML, handle_retrain,
        schema=vol.Schema({vol.Optional(ENTRY_ID): cv.string}))
    hass.services.async_register(
        DOMAIN, SERVICE_SUGGEST_CALIBRATION,
        handle_suggest_calibration,
        schema=vol.Schema({vol.Optional(ENTRY_ID): cv.string}),
        supports_response=SupportsResponse.ONLY)
    return True


async def async_setup_entry(
        hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = Coordinator(hass, entry)
    await coordinator.async_setup()
    hass.data[DOMAIN].setdefault("coordinators", {})[
        entry.entry_id] = coordinator
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(
        entry, PLATFORMS)
    return True


async def async_unload_entry(
        hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(
        entry, PLATFORMS)
    coordinators = hass.data[DOMAIN].get("coordinators", {})
    coordinator = coordinators.pop(entry.entry_id, None)
    if coordinator is not None:
        await coordinator.async_teardown()
    return unload_ok
