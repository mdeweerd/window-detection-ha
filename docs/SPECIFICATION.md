# Specification: window-detection-ha

Single source of truth for the `window-detection-ha` project (Home
Assistant custom integration `open_window_detection`). This document is
v0.1: it covers the scope agreed at project creation. The owner stated
this is at least part of the specification; further requirements land
as numbered FRs in new revisions of this file, in the same commit as
the code that implements them.

## Purpose and context

Detect whether a window is open from temperature (and optionally
humidity) measurements, inside a Home Assistant instance, by
implementing the adaptive-comfort window-opening algorithm of:

> Hom B. Rijal, Michael A. Humphreys, J. Fergus Nicol,
> "Development of a window opening algorithm based on adaptive thermal
> comfort to predict occupant behavior in Japanese dwellings",
> Japan Architectural Review, 2018.
> doi:10.1002/2475-8876.12043

This is the research paper proposed in
[dolezsa/thermal_comfort#143](https://github.com/dolezsa/thermal_comfort/issues/143)
("Window Open/Closed detection", closed as out of scope for that
integration). The algorithm, its equations and their provenance are
documented in `docs/ALGORITHM.md`.

The integration additionally learns from a real window contact sensor
when the user configures one: it compares the algorithm against the
measured state and trains a machine-learning model on the stored
history, so the three traces (algorithm, measurement, model) can be
compared on one graph.

Hard constraints:

- Home Assistant custom integration, custom_components layout
  (`custom_components/open_window_detection/`), no HACS requirement to
  function (manual copy works).
- Minimum Home Assistant version: 2024.1 (uses
  `async_forward_entry_setups`, `SupportsResponse`).
- Runtime dependencies: none. The algorithm, storage, comparison and
  ML modules import the Python standard library only and import nothing
  from `homeassistant` (framework-free, unit-testable without HA).
- No network access, no cloud, no external services.
- Python 3.12+ for the core modules (HA 2026.x runs 3.13).

## Roles

- Home owner (HA user): installs the integration, configures sensors,
  reads the entities, uses the dashboard and the services.
- Contributor/agent: reads this specification, `PLAN.md`, `TODO.md`,
  the project skill (`.agents/skills/window-detection-ha/SKILL.md`)
  and `MANIFEST.md` before touching the repository.

## Functional requirements

### FR-1: Algorithm-based open window detection

The integration computes the probability that the window is open using
the Rijal et al. equations (docs/ALGORITHM.md):

- comfort temperature from the exponentially weighted running mean of
  the outdoor temperature: `Tc = 0.481 * Trm + 14.3` (paper Eq. 4,
  alpha = 0.80);
- window-open logit from the departure `Dt = Ti - Tc`:
  `logit(p) = 2.020 * Dt - 0.5` (paper Table 6, centerline; deadband
  1.8 K);
- probability `p = e^logit / (1 + e^logit)` (paper Eq. 3).

Acceptance criteria:

- AC1.1 A `binary_sensor` entity reports the predicted window state,
  open when `p >= threshold_open` and closed when `p <= threshold_close`
  (hysteresis; defaults 0.55 / 0.45). Between the two thresholds the
  previous state is kept.
- AC1.2 A probability sensor reports `p` (0-100%).
- AC1.3 Alternative predictors selectable in options:
  `comfort_departure` (default, needs the outdoor sensor),
  `indoor` (paper Eq. 10: `logit = 0.349*Ti - 9.2`) and `outdoor`
  (paper Eq. 11: `logit = 0.241*To - 5.6`).
- AC1.4 The running mean `Trm`, the comfort temperature `Tc` and the
  departure `Dt` are exposed as diagnostic entities/attributes.
- AC1.5 Unit tests verify each equation against values computed
  independently from the paper's coefficients, the running mean update
  with alpha 0.80, and the hysteresis transitions.

### FR-2: Comparison with a measured window sensor

When a window contact `binary_sensor` is configured, each stored
sample also records the measured state. The integration computes
agreement metrics of each predictor (algorithm, ML) against the
measurement over the stored history and over the last 24 hours.

Acceptance criteria:

- AC2.1 Metrics: accuracy, precision, recall, F1, confusion counts
  (TP/FP/TN/FN), sample count; exposed as attributes on a comparison
  sensor and as a `sensor.agreement` entity (accuracy, 0-100%).
- AC2.2 No comparison entities are created when no window sensor is
  configured; when one is configured later, metrics use only samples
  that carry a measurement (earlier samples are not counted).
- AC2.3 Unit tests cover: perfect agreement, perfect disagreement,
  mixed confusion, empty history, missing measurement values.

### FR-3: Machine learning from history against the measurement

When a window sensor is configured and enough labelled history exists,
a logistic-regression model is trained on the stored samples (features:
indoor temperature, outdoor temperature, humidity when present,
running mean, comfort temperature, departure, time of day encoded as
sin/cos). The model replaces nothing: it adds a second predictor.

Acceptance criteria:

- AC3.1 Training is pure-Python (no dependency), deterministic, capped
  (fixed iteration count, L2 regularisation, feature standardisation).
- AC3.2 Minimum labelled samples (default 200) and both classes present
  are required; otherwise the ML entities stay unavailable and the
  reason is carried by the coordinator state (the ML binary still
  computes it for its attributes, but Home Assistant 2026.10 stores
  no extra state attributes for unavailable entities, so the reason
  surfaces through the coordinator rather than the state machine).
- AC3.3 The model is stored in the history database and survives
  restarts; retraining happens on a configurable interval (default 24h)
  and can be forced with a service.
- AC3.4 `binary_sensor.ml` (threshold/hysteresis as FR-1) and a
  probability sensor expose the model prediction; a trained model also
  stores its training metrics (FR-2 metrics on its training set).
- AC3.5 Unit tests: training reduces loss on a linearly separable
  fixture; a trained model separates the classes; persistence round-trip
  reproduces identical predictions; refusal to train on too few samples
  or single-class data raises/handles cleanly.

### FR-4: Graph comparing the three sources

The project provides a ready-to-paste Lovelace configuration that
plots, in one chart: the measured window state, the algorithm
probability and binary state, and the ML probability and binary state.

Acceptance criteria:

- AC4.1 A framework-free generator builds the YAML (apexcharts-card
  primary proposal, native history-card fallback).
- AC4.2 The service `open_window_detection.lovelace_config` returns the
  YAML for the caller's entity ids (response data).
- AC4.3 A static example lives in `docs/LOVELACE.md` with installation
  instructions for both chart proposals.
- AC4.4 Unit tests verify the generated YAML contains one series per
  source and references exactly the entity ids passed in.

### FR-5: Durable history storage, separate from the recorder

All samples, models and the running-mean state are stored in a SQLite
database owned by the integration, independent of the HA recorder
database, at a user-selectable location.

Acceptance criteria:

- AC5.1 Default path `<HA config dir>/open_window_detection/history.db`;
  the user can select any directory (absolute path or relative to the
  config dir) in options.
- AC5.2 Nothing is ever deleted by default: retention is 0 (keep
  forever); a positive retention (days) prunes only samples strictly
  older than the retention, never the running-mean state or models.
- AC5.3 Restart, reload, upgrade and reconfiguration never lose data:
  the schema is versioned and migrations are additive; WAL journaling;
  the running mean is persisted and restored across restarts.
- AC5.4 Services `export_csv` (full history to a CSV file) and
  `delete_data` (explicit, confirmed deletion of all data for one entry)
  cover backup and local data control.
- AC5.5 Unit tests: reopen round-trip, migration v1->v2 preserves rows,
  retention prunes only old samples, unique-timestamp insert replaces
  (never duplicates) a sample, WAL mode active.

### FR-6: Home Assistant integration behaviour

- AC6.1 Config flow with validation: indoor temperature sensor
  (required), outdoor temperature sensor (required in
  `comfort_departure` mode), humidity sensor (optional), window contact
  sensor (optional), plus an options flow for thresholds, storage
  directory, retention, predictor mode and ML settings.
- AC6.2 Entities: `binary_sensor.<name>_algorithm`,
  `binary_sensor.<name>_ml`, probability sensors for both, comfort
  temperature, running mean, agreement (only with a window sensor).
- AC6.3 Updates are event-driven on source entity changes, throttled
  to a minimum interval (default 60 s), plus a periodic refresh
  (default 300 s) so the running mean keeps moving.
- AC6.4 On startup the last stored sample restores the entity states
  without waiting for a source change, and the hysteresis decision
  continues from the restored sample (an in-band reading keeps the
  previous decision instead of reporting undecided).
- AC6.5 Removing the entry takes the entities off duty (on the
  pinned Home Assistant stack they read unavailable rather than
  disappear from the state machine); the database file is
  only deleted through the explicit `delete_data` service.

### FR-7: Entity/service contract

- AC7.1 Services: `lovelace_config` (response), `export_csv`,
  `delete_data`, `retrain_ml` (all per config entry, selection by
  entry id; `delete_data` and `export_csv` take the target directory
  or file path).
- AC7.2 All user-visible strings live in `strings.json` /
  `translations/en.json`.
- AC7.3 Invalid or unavailable source sensors leave the previous state
  and set a diagnostic attribute; the integration never raises into the
  HA event loop.

### FR-8: Calibration helper

- AC8.1 A `suggest_calibration` service (response) replays the stored
  history through every predictor (`comfort_departure`, `indoor`,
  `outdoor`) and a grid of threshold pairs (open 0.50..0.95,
  close 0.05..open-0.05, step 0.05), scores each combination against
  the measured window sensor with the FR-2 metrics and returns the
  best (F1 first, accuracy as tie-break) with the best combination
  per predictor as `alternatives`.
- AC8.2 The replay follows the runtime path exactly: the running mean
  folds over the stored outdoor series, probabilities come from the
  paper equations, and the hysteresis decides the open/closed state
  (FR-1 AC1.1); unmeasured samples are never counted (FR-2 AC2.2).
- AC8.3 The suggestion is returned, never applied; the user applies
  it through the options flow.
- AC8.4 Calibration refuses with a reason when no window sensor is
  configured, when fewer than 30 labelled samples exist, or when the
  labelled history is single-class.

### FR-9: Humidity-aware variant (house extension)

The paper names humidity as an unmodeled influence; FR-9 adds an
optional, clearly labeled house extension, not a paper equation
(the extension constants live in `algorithm.py` next to the paper
constants and are marked as house constants).

- AC9.1 With the default `humidity_sensitivity` 0 the algorithm
  output is bit-identical to FR-1; the paper path never changes.
- AC9.2 With `humidity_sensitivity` set (kelvin per 10 %RH around
  a 50 %RH midpoint) and a humidity reading present, the comfort
  temperature shifts linearly: `Tc' = Tc + s * (RH - 50) / 10`; the
  departure, probability and deadband follow from `Tc'`.
- AC9.3 Without a humidity reading the adjustment is inactive,
  whatever the sensitivity.
- AC9.4 The calibration replay (FR-8) stays paper-pure: it never
  applies the humidity shift.
- AC9.5 The adjustment applies only to the `comfort_departure`
  predictor; the `indoor` and `outdoor` predictors are untouched.
- AC9.6 The sensitivity is set in the options flow
  (`humidity_sensitivity`, float, default 0).

## Data model

SQLite schema (database owned by the integration, FR-5):

```
meta(key TEXT PRIMARY KEY, value TEXT)
    schema_version, running_mean, running_mean_ts, entry_<id>_options
samples(ts INTEGER PRIMARY KEY,      -- unix seconds (unique per AC5.5)
        indoor REAL NOT NULL, outdoor REAL NOT NULL,
        humidity REAL, trm REAL NOT NULL, tcomf REAL NOT NULL,
        p_algo REAL NOT NULL, algo_open INTEGER,
        p_ml REAL, ml_open INTEGER, ref_open INTEGER)
models(id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL,
       features TEXT NOT NULL,     -- JSON feature name list
       weights TEXT NOT NULL,     -- JSON {means, stds, w, b}
       train_rows INTEGER NOT NULL, metrics TEXT NOT NULL,
       is_active INTEGER NOT NULL DEFAULT 0)
```

## Non-functional requirements

- NFR-1 Stdlib-only core: `algorithm.py`, `calibration.py`,
  `storage.py`, `comparison.py`, `ml.py`, `lovelace.py`, `models.py`
  import only the standard library; the HA-facing modules stay thin adapters.
  Verified by the unit tests running without `homeassistant` installed.
- NFR-2 Tests per feature (FR sections carry their test criteria); CI
  green end to end (lint, pre-commit, analysis, tests); one process per
  test file; `bash scripts/run-tests.sh` mirrors the CI locally.
  Behaviour tests for the config and options flows live in
  `tests/behavior/` and run in the CI behaviour job against a pinned,
  matched `homeassistant` + `pytest-homeassistant-custom-component`
  pair; they are skipped cleanly locally when that stack is absent.
  The CI coverage job measures line coverage of the framework-free
  core with pytest-cov and reports it in the job log (stage 8 of
  `scripts/run-tests.sh` mirrors it, skipped cleanly without
  pytest-cov).
- NFR-3 `MANIFEST.md` lists every file, updated in the same commit as
  any tree change; the harness manifest coverage check fails the
  pipeline on drift (see `tools/window_detection_ha_check/harness.py`).
- NFR-4 Security: no network, no secrets, no shell, no eval. Source
  values are validated as finite numbers within physical bounds
  (-60..80 degC, 0..100 %RH). The storage directory is resolved under
  the HA config dir or taken as an absolute path validated to exist;
  CSV export paths must fall under the HA config dir (no arbitrary
  write). The `delete_data` service requires the confirm flag. All
  processing stays in the local instance.
- NFR-5 Data protection: only local storage; retention under user
  control (FR-5); export and explicit deletion provided (AC5.4);
  no personal data beyond home sensor measurements.
- NFR-6 Performance: O(1) work per source event; ML training capped
  (max 400 iterations, early stop on loss delta) and runs in the HA
  executor thread; storage writes batched per event.
- NFR-7 Repository hygiene: pre-commit hooks (mechanical checks only),
  ruff analysis (E, F, W; line length 88), per-file test isolation,
  issue forms and pull request template per the reporting contract,
  action log appended per session (`docs/action-log.md`, see the
  deviation note in the Locations section of the project skill:
  GitHub exposes no wiki API through the push connector used here).
- NFR-8 The algorithm constants are never inlined: they live in
  `algorithm.py` with their paper equation references and are imported
  everywhere else. House constants (FR-9 humidity extension) live in
  the same module, clearly labeled as not paper-derived.

## Acceptance criteria summary

A clean clone, `bash build.sh` (which runs `scripts/run-tests.sh`),
and the CI pipeline on a pushed commit prove: harness selftest and
structure, syntax, pre-commit, ruff, unit tests of FR-1..FR-5 and
FR-8/FR-9 logic with a coverage report of the framework-free core,
and
the HA import smoke against the pinned Home Assistant version
(2026.12.0) with the custom component importable and its manifest
valid.

## Out of scope

- Actuation: the integration never opens or closes anything.
- Camera, CO2 or multi-room inference; one config entry = one room.
- Cloud or remote access; the HACS default listing itself (the
  repository is prepared for it, see docs/HACS.md; the submission is
  an owner action, see PLAN.md).
- Replacing the reference sensor: the measurement is ground truth for
  comparison, never corrected by the predictors.
