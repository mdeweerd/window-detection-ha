# Plan

Phases group the FRs of docs/SPECIFICATION.md by value and dependency.
A phase item gets a short "Done" paragraph (what exists, what is
deliberately left, commit) when it is delivered.

## Phase 0 - Environment and scaffolding

Repository skeleton, specification, plan, TODO, MANIFEST, project
skill, structural harness (manifest coverage + selftest), local test
launcher, build.sh mirror, CI workflow set (lint/analyse/test +
platform smoke), issue forms, pull request template, action log.

Done (session 1, initial commit, docs/action-log.md): specification,
plan, TODO, MANIFEST, project skill, harness with selftest and
manifest coverage, staged launcher, build.sh, the four workflows,
issue forms and PR template committed. Deliberately left: the
MISTRAL_API_KEY repository secret (owner-only, Settings, Secrets and
variables, Actions).

## Phase 1 - Algorithm core (FR-1, FR-7 partial)

Rijal equations in `algorithm.py` (running mean, comfort temperature,
three predictors, hysteresis), entity layer (binary sensor,
probability and diagnostic sensors), config/options flow, event-driven
coordinator. Tests: equation values, running mean, hysteresis,
threshold transitions.

Done (session 1, initial commit): algorithm.py carries Eq. 4, Table 6
departure regression with the 1.8 K deadband, Eq. 3, Eq. 10/11
alternative predictors, alpha-0.80 running mean, hysteresis;
binary_sensor.py and sensor.py expose the FR-1 entities; config_flow.py
covers the user and options steps; the coordinator in __init__.py is
event-driven with throttling. Tests: tests/test_algorithm.py. Left:
pytest-homeassistant-custom-component behaviour tests (Later).

## Phase 2 - Durable storage (FR-5)

`storage.py`: SQLite history store, versioned schema, WAL, retention
(default keep forever), running-mean persistence, CSV export, delete
service backing. Tests: round-trip, migration, retention, uniqueness.

Done (session 1, initial commit): storage.py with WAL, schema v2 and
additive migration, retention 0 default, ts-unique replace, running
mean and model persistence, export_csv, delete_all_data; the
export_csv/delete_data services in __init__.py; the storage directory
selectable in options. Tests: tests/test_storage.py.

## Phase 3 - Comparison with the measured sensor (FR-2)

`comparison.py`: confusion counts and metrics (accuracy, precision,
recall, F1) over all-history and rolling 24h; comparison entities
created only when a window sensor is configured. Tests: agreement
matrices, edge cases.

Done (session 1, initial commit): comparison.py (confusion, metrics,
24 h window), the agreement sensor (accuracy entity, full metrics in
attributes), entities created only with a window sensor; unmeasured
samples never counted. Tests: tests/test_comparison.py.

## Phase 4 - Machine learning (FR-3)

`ml.py`: deterministic logistic regression (standardisation, L2,
capped iterations), model persistence in the history database,
training cadence and forced retrain service, ML entities. Tests:
separable-fixture convergence, persistence round-trip, refusal on
insufficient/single-class data.

Done (session 1, initial commit): ml.py (standardised features, L2,
capped iterations, refusal cases), model persistence in the history
database, retrain cadence plus retrain_ml service, ML binary and
probability entities with an unavailable-reason. Tests:
tests/test_ml.py.

## Phase 5 - Graph proposal and services (FR-4, FR-7)

`lovelace.py`: YAML generator for the three-source comparison chart;
`docs/LOVELACE.md` with the paste-ready configs; services wired
(lovelace_config response, export_csv, delete_data, retrain_ml).
Tests: generator content.

Done (session 1, initial commit): lovelace.py (apexcharts-card
proposal plus native history fallback, series omitted when their
source does not exist), the lovelace_config response service,
docs/LOVELACE.md with both variants and the CSV export path, all four
services registered with validation. Tests: tests/test_lovelace.py.

## Phase 6 - Calibration helper (FR-8)

`calibration.py`: replay of the stored history through every
predictor and a threshold grid, scored against the measured
sensor; `suggest_calibration` service returning the best
combination and the per-predictor alternatives. Tests: replay
correctness, ranking, refusal cases.

Done (session 2): calibration.py (replay over the stored series,
135-pair threshold grid, FR-2 metric ranking with F1 first then
accuracy, refusal cases), the suggest_calibration response
service wired in __init__.py (suggestion returned, never
applied), strings and translations, README, spec FR-8. Tests:
tests/test_calibration.py.

## Phase 7 - Home Assistant behaviour tests (NFR-2)

`tests/behavior/`: config and options flow interaction tests run
against the real HA flow machinery via pytest-homeassistant-custom-
component; a CI behaviour job pins a matched homeassistant +
pytest-homeassistant-custom-component pair; run-tests.sh stage 7 runs
them locally when the stack is present.

Done (session 3): tests/behavior/test_flows.py (six tests: entry
creation, optional window sensor, non-binary window sensor rejection,
options update, inverted-threshold and negative-retention validation),
the behaviour job in test.yml with details-wrapped failure comments,
run-tests.sh stage 7/7 with a clean local skip. Deliberately left:
entity-level behaviour tests (setup, coordinator ticks) - the unit
suite covers the logic and the flow layer is now pinned.

## Phase 8 - Humidity-aware variant (FR-9)

Optional, clearly labeled house extension: the comfort temperature
shifts linearly with relative humidity (K per 10 %RH around a
50 %RH midpoint) for the comfort_departure predictor; default 0
keeps the paper result bit-identical; the calibration replay stays
paper-pure.

Done (session 3): algorithm.py evaluate() gains humidity and
humidity_sensitivity keyword arguments with house constants
labeled next to the paper constants; __init__.py passes the
humidity reading and the option; the options flow exposes
humidity_sensitivity (float, default 0) with strings and
translations; spec FR-9 (AC9.1-AC9.6), NFR-8 amended,
docs/ALGORITHM.md scope note, README options. Tests: six tests in
tests/test_algorithm.py (bit-identical default, linear shift,
negative sensitivity, missing humidity inactive, other predictors
untouched, calibration replay paper-pure).

## Phase 9 - HACS listing preparation (no publication)

`hacs.json` at the repository root, the harness checks it, and
docs/HACS.md carries the owner-only publication checklist
(release tag matching the manifest version, brands repository,
pull request to hacs/default). Nothing is submitted: publication
stays an owner action.

Done (session 3): hacs.json (name, render_readme: true - no
info.md, homeassistant floor 2026.10.4, the oldest version the CI
exercises), docs/HACS.md checklist, README installation section
(HACS custom repository now, default listing later), the harness
requires hacs.json with name and homeassistant keys, spec Out of
scope reworded. Session 3 closed: phases 7-9 delivered.

## Later / on demand

- HACS listing publication: the owner actions listed in
  docs/HACS.md (repository settings, brands, release v0.1.0,
  pull request to hacs/default); the repository side is ready.

## Phase 10 - Test strategy hardening (session 4, TODO T1-T4)

The test-expert review (docs/action-log.md, session 4) found four
gaps; each closes as its own delivery. Done items are appended
below.

Done (session 4, T4): invariant tests in tests/test_algorithm.py -
probability strictly inside (0, 1) and monotone over a 81-point
departure sweep, the logit clamp keeps sigmoid finite, the running
mean never leaves the observation range and folds exactly as
(1-alpha)*To + alpha*previous over a 200-step seeded walk, and the
hysteresis rule holds over a 500-step seeded random walk (open
at/above, closed at/below, unchanged strictly between). All
deterministic (fixed seeds).

Done (session 4, T3): a coverage job in test.yml runs the whole
unit suite in one pytest process with pytest-cov
(pytest 8.3.4 / pytest-cov 7.1.0 pinned) over
custom_components/open_window_detection, reports per file with
term-missing in the job log and as an artifact, and carries the
details-wrapped failure comment pattern; run-tests.sh gains stage
8/8 (same command, skipped cleanly without pytest-cov), stages
renumbered; spec NFR-2 and the acceptance summary now name the
coverage report. The framework-free core files the unit suite
imports are the measurable base; HA-facing modules are exercised
by the behaviour job.

Session 5 re-review (test case audit): the four phase-10 gaps were
re-checked against the current tree; T1 (entity-level behaviour
tests) and T2 (service behaviour tests) remain the only runtime
gaps, plus two new items: T5 (ML zero-variance feature guard has
no test) and T6 (the coverage job reports but enforces no floor).
Each closes as its own delivery in session 5.

Done (session 5, T1): tests/behavior/test_entities.py runs six
entity-level behaviour tests through the real setup path: the
entity set with and without a window sensor (AC6.2), one source
event driving the paper equations across the entity set plus the
running-mean fold on the second event (AC6.3), invalid sources
(unavailable, unknown, non-numeric, NaN, inf, out of physical
bounds) keeping the previous state without raising (AC7.3,
NFR-4), startup restore from a pre-seeded history database
(AC6.4), the event throttle with the default minimum and its 0
override (AC6.3), and unload removing the entities (AC6.5).
The store is isolated per test through the storage_dir option.

Done (session 5, T2): tests/behavior/test_services.py drives the
FR-7 services through the real HA service bus against a loaded
entry and a seeded store - the lovelace_config response naming the
configured entities, the unknown config_entry_id refusal, the
export_csv happy path under the config directory plus the NFR-4
absolute-path refusal, delete_data refusing without confirm and
emptying the history with it, the retrain_ml refusal path
completing without an exception, and suggest_calibration with its
no-window-sensor and short-history refusals (AC8.4) and a positive
40-sample suggestion that is never applied to the entry options
(AC8.1, AC8.3). MANIFEST +1 row; TODO T2 checked.

Done (session 5, T5): tests/test_ml.py gains a zero-variance test -
a constant outdoor column falls back to std 1.0 (no division by
zero in the feature scaler) and the logistic training still
separates the classes on the remaining features (AC3.5).

Done (session 5, T6): the coverage gate. The CI coverage job and
run-tests.sh stage 8 now pass --cov-fail-under (COVERAGE_FLOOR,
workflow env, default in the script) so NFR-2 is a gate instead of
a report; the floor is calibrated just under the measured total.

Done (session 5, follow-up): the two entity cases the superseded
dev/behaviour-runtime branch uniquely covered are folded into the
merged suite (tests/behavior/test_entities.py): the periodic
refresh publishes a full entity set without any source event
(AC6.3, async_fire_time_changed over a 2 s scan interval) and
changed entry options (thresholds) apply after a reload while the
stored sample restores the entity values (AC6.3, AC6.4). The branch
itself is reset to main's state: its parallel T1/T2 tests and its
runtime fixes duplicate what PRs #12 and #13 already merged, and
its CI failures were the pre-fix async_setup boolean and un-awaited
initial update bugs.

Done (session 6, services.yaml): a Home Assistant 2026.12 error
popup ("Failed to load services.yaml for integration:
open_window_detection", logged from homeassistant/helpers/service.py
when the action UI loads service descriptions) surfaced that the
integration registers services without shipping a services.yaml.
Added custom_components/open_window_detection/services.yaml with the
five services and their fields, text kept identical to
strings.json / translations/en.json; spec AC7.2 amended. The
manifest issue_tracker was already in place: HA uses it for its
report-issue link whenever it attributes an error to the
integration (traceback or source path under custom_components);
errors raised entirely inside core helper code, like this one,
still propose the core repository and cannot be redirected from
the integration side.

Done (session 7, T8, issue #16): the reported setup failure
(sqlite3.ProgrammingError: SQLite objects created in a thread can
only be used in that same thread, raised from HistoryStore
get_meta on the first executor job after creation) is a real
threading bug: the connection was opened with the sqlite default
check_same_thread=True while the coordinator creates the store on
one executor thread and then shares it with other executor threads
and the event loop. storage.py now opens the connection with
check_same_thread=False and serializes every HistoryStore method
through a reentrant lock, and tests/test_storage.py gains two
regression tests: a cross-thread read/write round trip (the exact
#16 failure mode) and 8 concurrent writer threads landing 40
samples without loss. CI also exposed a latent race in the periodic
refresh behaviour test: HA 2026.10 runs async_track_time_interval
jobs as background tasks which async_block_till_done ignores by
default, so the test read the entities before the interval tick
finished; it now blocks with wait_background_tasks=True.

Done (session 7, T9, issue #15): the services.yaml fix delivered by
PR #18 had no regression test. tests/behavior/test_service_descriptions.py
now drives the same loader as the action UI
(homeassistant.helpers.service.async_get_all_descriptions) against
a loaded entry and asserts all five services carry a name and a
description from the shipped services.yaml (empty or removed file
fails the test, reproducing the #15 symptom), plus a drift check
that the described set matches the registered set. MANIFEST +1 row.
