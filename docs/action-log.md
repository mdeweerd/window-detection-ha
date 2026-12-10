# Action log

Append-only: one entry per session, newest at the bottom. Never
rewrite or delete a past entry.

## 2026-12-10 - Session 1: project creation, phases 0 to 5

Actor: Vibe agent (GLM), for Mario DE WEERD.

Goal: create the window-detection-ha repository implementing the
Rijal et al. (2018) open-window algorithm for Home Assistant
(proposed in dolezsa/thermal_comfort#143), with comparison against a
measured window sensor, machine learning from history, a
three-source comparison graph and durable separate storage; then
implement and test each feature.

Actions and objects:

- Decisions: repository public, named window-detection-ha
  (owner choice). Domain open_window_detection. The full text of
  the paper equations was recovered from the open-access PDF
  (doi:10.1002/2475-8876.12043) and documented in docs/ALGORITHM.md.
- Phase 0: specification (docs/SPECIFICATION.md, FR-1..FR-7,
  NFR-1..NFR-8), PLAN.md, TODO.md, MANIFEST.md, project skill
  (.agents/skills/window-detection-ha/SKILL.md), structural harness
  with selftest (tools/window_detection_ha_check/harness.py), staged
  local launcher (scripts/run-tests.sh), build.sh, CI workflows
  (lint, analyse, test, ai-analysis), issue forms and pull request
  template, .gitignore, .pre-commit-config.yaml, pyproject.toml,
  LICENSE (MIT).
- Phase 1: algorithm.py (Eq. 4 comfort temperature, Table 6
  departure regression with the 1.8 K deadband, Eq. 3 probability,
  Eq. 10/11 alternative predictors, alpha-0.80 running mean,
  hysteresis), entities (binary_sensor.py, sensor.py), config and
  options flows, coordinator in __init__.py.
- Phase 2: storage.py (SQLite, WAL, versioned schema with additive
  migration v1->v2, retention default 0, running-mean persistence,
  CSV export, explicit delete).
- Phase 3: comparison.py (confusion counts, accuracy, precision,
  recall, F1, 24 h window), agreement entity.
- Phase 4: ml.py (standardised-features logistic regression, L2,
  capped iterations, refusal cases), model persistence, retrain
  cadence and service.
- Phase 5: lovelace.py (apexcharts-card proposal plus native
  fallback), docs/LOVELACE.md, services lovelace_config, export_csv,
  delete_data, retrain_ml.
- Tests: 54 unit tests over 5 files (one process per file in CI and
  locally), all green locally on Python 3.12; harness selftest and
  coverage green.

Pinned versions and jobs (definition of done, phase 0):

- CI runners: ubuntu-latest; jobs: lint (harness + syntax +
  pre-commit), analyse (ruff 0.8.4), test (pytest 8.3.4, per-file),
  platform-smoke (homeassistant 2026.12.0).
- Local: Python 3.12.14, stdlib only for the core modules.

Security pass (what was checked): no network, no secrets in the
tree (the MISTRAL_API_KEY workflow secret must be added by the
owner in the repository settings), source values validated within
physical bounds, export path confined under the HA config
directory, delete_data requires confirm, the forbidden cases
(unmeasured samples are never counted; no comparison entities
without a window sensor) verified as failing tests.

Repository bootstrap correction: the ai-analysis workflow now
skips with a notice when the MISTRAL_API_KEY secret is absent,
so a fresh clone stays green before the owner adds the secret.

Open questions and next steps: add the MISTRAL_API_KEY secret to
enable the AI analysis workflow; first CI run to confirm green
end to end; deeper pytest-homeassistant-custom-component behaviour
tests and a calibration helper stay in PLAN.md (Later / on demand).

Repository bootstrap correction (2): the first PR check run showed
one ruff 0.8.4 finding, an unused Iterable import in storage.py
(F401); it is removed. During the branch push, transcription
corruption was found and fixed in seven files plus README,
pre-commit config and MANIFEST (backticks and characters lost in
an earlier push); every file on dev/bootstrap now matches the
local git blob hash byte for byte.

Repository bootstrap correction (3): the analyse workflow now
posts its ruff findings as a PR comment when it fails (the logs
are otherwise unreachable through the hosting API). The findings
were: F821 undefined name `replace` at two ML scoring sites in
__init__.py (a genuine runtime bug: the dataclasses import was
missing; fixed) and E741 ambiguous `l` in the harness manifest
check (renamed). The next CI run verifies the fix.

Repository bootstrap correction (4): the Home Assistant smoke
job needed two runner adjustments. First, homeassistant 2026.12
requires Python 3.14.2 or newer (requires-python in its
pyproject.toml), so the job now sets up Python 3.14 before the
install. Second, HA 2026.12 no longer exposes a __version__
attribute on the homeassistant package; the printed version now
comes from importlib.metadata, which reads the installed
distribution metadata and is immune to core refactors.

Repository bootstrap correction (5): the integration used
cv.config_entry_domain_config_schema, which does not exist in the
pinned homeassistant 2026.12.0 (the helper was never in that
release; the contributors documentation defines
config_entry_only_config_schema as the pattern for integrations
without YAML support). The CONFIG_SCHEMA in __init__.py now uses
cv.config_entry_only_config_schema(DOMAIN), matching the
documented pattern.

Repository bootstrap correction (6): the platform smoke job caught
a genuine import defect that static analysis cannot see (ruff
never resolves imported names inside the target module): the
entity modules imported the UID_* unique-id suffixes from .const
while they were defined in __init__.py, and sensor.py referenced
UID_AGREEMENT, which was defined nowhere. All UID suffixes now
live in const.py and __init__.py imports them from there. The CI
failure comments (ruff findings, HA smoke log) are now wrapped in
a collapsible <details> block, so the pip download noise stays
collapsed and the traceback is the first visible line.

Session close: PR #1 squash-merged into main as 23f6683d after a
green end-to-end check run on the branch head (unit tests,
harness/syntax/pre-commit, ruff, Home Assistant import smoke: all
success). The CI log technique of this session (failure logs posted
as PR comments, wrapped in a collapsible details block because the
hosting API exposes no job logs and install noise buries the
traceback) is recorded in the setup-new-project skill, section 3.2
of references/ci-reference.md, and synchronized to the skills
reference repository (commit e1484036, blob verified). Next step
left to the owner: add the MISTRAL_API_KEY secret to enable the
AI analysis workflow.

## 2026-12-10 - Session 2: manifest as a table (project and setup
skill)

Actor: Vibe agent (GLM), for Mario DE WEERD.

Goal: move the file manifest to a two-column Markdown table
excluded from mdformat, in the project and in the setup-new-project
skill; then continue the project.

Actions and objects:

- Setup skill (mdeweerd/skills, commit cbb6e196): MANIFEST.md is
  now specified as a two-column table (backticked path, short
  description) parsed by the harness row regex and excluded from
  mdformat; SKILL.md (definition of done), local-tooling.md
  (sections 1 and the 3.1 template: MANIFEST_ROW_RE and table
  selftest fixtures) and project-skill-base.md (Locations bullet)
  updated; push base64 byte-exact, blobs verified.
- Project: MANIFEST.md converted to a table (44 rows, paths and
  descriptions unchanged); harness.py parses table rows
  (MANIFEST_ROW_RE) and its selftest fixtures use tables; the
  project skill documents the table and the formatter exclusion;
  .pre-commit-config.yaml carries the exclusion note. Verified
  locally before the push: harness selftest OK, and a synthetic
  tree with the 44 stub files passes 44/44 with 0 ghosts.

Security pass: no new surface (documentation and a parser regex
change); the manifest coverage check still fails on drift, now on
table rows.

Next step: continue with the PLAN.md Later/on demand items.

Session 2 (continued): Phase 6 delivered (FR-8 calibration
helper, moved in from Later/on demand on user direction).
calibration.py replays the stored history through every
predictor and a 135-pair threshold grid, scores each
combination with the FR-2 metrics (F1 first, accuracy as
tie-break) and returns the best with per-predictor
alternatives; refusals: no window sensor, fewer than 30
labelled samples, single-class history. The
suggest_calibration response service is wired in __init__.py
(suggestion returned, never applied), strings and translations
updated, the HA import smoke now also imports calibration.
Tests: tests/test_calibration.py (13 tests: replay matches
the paper equations, ranking and determinism, refusal cases);
the full local suite (67 tests) passes. Spec: FR-8 added,
NFR-1 and the acceptance summary updated; PLAN phase 6 with
Done paragraph; README services list. Security pass: read-only
replay over stored data, no new input beyond the entry id,
refusal paths tested as failing cases.

Session 3: Phase 7 delivered (Home Assistant behaviour
tests, moved in from Later/on demand on user direction).
tests/behavior/test_flows.py runs six flow tests against
the real HA flow machinery via pytest-homeassistant-
custom-component: user flow entry creation (title from
name, sensor data keys), optional window/humidity sensors,
the binary_sensor prefix rule (InvalidData at the schema
level, flow guard checked directly), options flow update
of entry.options, and
the inverted-threshold and negative-retention validation
errors. The CI behaviour job in test.yml pins the matched
pair homeassistant 2026.10.4 + pytest-homeassistant-
custom-component 0.13.375 (Python 3.14, importlib.metadata
version probe, details-wrapped failure PR comment, log
artifact); run-tests.sh gains stage 7/7 (renumbered from
six stages) running the same pytest command locally with a
clean skip when the stack is absent. Spec NFR-2 updated;
PLAN phase 7 with Done paragraph; MANIFEST +2 rows.
Security pass: tests and CI only, no runtime change, no
new input surface.

Session 3 (continued): Phase 8 delivered (humidity-aware
variant FR-9, moved in from Later/on demand on user
direction). The comfort temperature gains an optional linear
shift with relative humidity (kelvin per 10 %RH around a
50 %RH midpoint), clearly labeled as a house extension and
NOT a paper equation: algorithm.py evaluate() takes humidity
and humidity_sensitivity keyword arguments, house constants
sit next to the paper constants with a non-paper label,
__init__.py passes the humidity reading and the option, the
options flow exposes humidity_sensitivity (float, default 0)
with strings and translations. Default 0 is bit-identical to
FR-1 (tested), a missing humidity reading is inactive
(tested), the indoor and outdoor predictors are untouched
(tested), and the calibration replay (FR-8) never applies the
shift (tested through replay()). Spec: FR-9 AC9.1-AC9.6,
NFR-8 amended for house constants, acceptance summary
updated; docs/ALGORITHM.md scope note rewritten; README
options; PLAN phase 8 with Done paragraph. Tests: six tests
in tests/test_algorithm.py (20 total in the file, full local
suite green). Security pass: no new input surface beyond a
float option; the humidity reading is already validated
(0..100 %RH, NFR-4).

Session 3 (continued): Phase 9 delivered (HACS listing
preparation; the publication itself is deliberately NOT done).
hacs.json at the repository root (name, render_readme: true
because there is no info.md, homeassistant floor "2026.10.4" -
the oldest Home Assistant version the CI exercises, the same
pinned pair as the behaviour job); docs/HACS.md carries the
owner-only publication checklist (repository description and
topics, home-assistant/brands, release tag v0.1.0 matching the
manifest version, pull request to hacs/default, re-checking
the current process against the HACS publishing docs because
the requirements may have moved with the Home Assistant
Marketplace); README gains a HACS custom-repository
installation section and states the CI-tested HA floor; the
harness now requires hacs.json to exist, parse, and carry the
name and homeassistant keys; MANIFEST +2 rows; spec Out of
scope reworded (the listing submission stays an owner action);
PLAN phase 9 closes session 3 (phases 7-9). Facts verified
against the hacs.json reference on the Home Assistant
contributors site and the HACS publishing docs. Security
pass: metadata only, no runtime code touched.

Session 4: test strategy review (software test expert pass,
before any implementation). Inventory: 73 unit tests across six
framework-free files (FR-1/2/3/4/5/8/9 acceptance criteria
covered, one process per file), six flow behaviour tests on the
pinned HA test stack, the HA import smoke, the harness structure
check, ruff and pre-commit. Strengths: the numeric core is
tested against hand-computed paper values and refusal paths;
behaviour tests pin the flow contract including the modern HA
schema-level validation; the CI pins a matched
homeassistant/PHACC pair. Gaps found: (1) the FR-6/FR-7 runtime
contract is untested - throttled event-driven updates, periodic
refresh, startup restore from the stored sample, unload, the
services, and the invalid-source rule (AC7.3) - exactly the
adapter layer that touches user data (PLAN phase 7 left it
deliberately); (2) the acceptance summary promises coverage but
no CI job measures it; (3) the numeric core has no invariant or
property tests (bounds, monotonicity, running-mean boundedness,
hysteresis consistency); (4) options-applied-after-reload is
only covered at the flow level, not at the entity level. The
four gaps are recorded as TODO items T1-T4; implementation
follows in this session.

Session 4 (continued): T4 delivered (algorithm invariant
tests). Four new tests in tests/test_algorithm.py: probability
strictly inside (0, 1) and monotone over a departure sweep, the
logit clamp keeps sigmoid finite at both extremes, the running
mean never leaves the observation range and folds exactly as
(1-alpha)*To + alpha*previous over a 200-step seeded walk, and
the hysteresis rule holds over a 500-step seeded random walk.
All deterministic (random.Random(1234)); 24 tests in the file,
full local suite green. Security pass: tests only.

Session 4 (continued): T3 delivered (CI coverage job). The
acceptance summary promised coverage but nothing measured it.
A coverage job in test.yml runs the whole unit suite in one
pytest process with pytest-cov (pytest 8.3.4, pytest-cov 7.1.0
pinned) over custom_components/open_window_detection, reports
per file with term-missing in the job log and as an artifact,
and carries the annotations plus details-wrapped failure
comment pattern. run-tests.sh gains stage 8/8 mirroring it
(same command, skipped cleanly without pytest-cov; stages
renumbered). Spec NFR-2 and the acceptance summary updated.
Measurable base: the framework-free files the unit suite
imports; the HA-facing modules belong to the behaviour job.
Security pass: CI and docs only.

Session 5: test review pass (test case audit, per user
direction). Re-checked the phase-10 findings against the
current tree and audited every test file against its ACs:
the unit suites still match AC1.5, AC2.3, AC3.5, AC5.5 and
AC8.2 (equation values computed independently, refusal
paths, migration, retention, replay), no regression found.
Remaining gaps, recorded as TODO items T1-T6: the runtime
layer has no tests at all - T1 entity-level behaviour tests
(AC6.2 entities, AC6.3 throttle and periodic, AC6.4 startup
restore, AC6.5 unload, AC7.3 invalid sources, options applied
after reload), T2 service behaviour tests (lovelace_config,
export_csv happy path and NFR-4 path-traversal refusal,
delete_data confirm, retrain_ml, suggest_calibration with
its refusal reasons), T5 a zero-variance ML feature column
falls back to std 1.0 in ml.train but nothing pins it, and
T6 the coverage job reports but never fails (add
--cov-fail-under, calibrated from the measured value).
Delivery plan: one branch/PR per item group, CI green before
each squash-merge.

Session 5 (continued): T1 delivered (entity-level behaviour
tests). tests/behavior/test_entities.py sets up real config
entries (storage_dir option pointed at a temporary directory so
the SQLite store is isolated per test) and covers: the entity
set with and without a window sensor (AC6.2 - agreement and ML
entities only with one), one source event producing the paper
equation values on the probability, comfort temperature, running
mean and binary entities plus the alpha-0.80 fold on the second
event (AC6.3), invalid sources (unavailable, unknown, abc, NaN,
inf, -100, 900 degC) keeping the previous state without raising
(AC7.3, NFR-4) including the missing-outdoor guard of the
comfort_departure predictor, startup restore from a pre-seeded
history.db (AC6.4), the event throttle at the default 60 s
minimum and with min_event_interval 0 (AC6.3), and unload
removing the entities from the state machine (AC6.5). MANIFEST
+1 row; TODO T1 checked.

- Session 5 (continued, PR #12 fix-up): the CI behaviour run
  surfaced three real runtime bugs, all fixed in the integration
  rather than the tests. (1) `async_setup` did not return a
  boolean ("Integration did not return boolean"), so a real HA
  setup always failed; it now returns True (the smoke job only
  imports, so it never caught this). (2) Every entity called the
  async `_async_update()` in `async_added_to_hass` without
  `await`, so the initial entity state was never written: the
  startup restore (AC6.4) and the pre-first-event state were
  broken, with a RuntimeWarning as the only symptom. (3) The
  entities passed `Coordinator.async_add_listener(...)` (which
  returned None) to `async_on_remove`, so entity removal broke
  and the coordinator kept dangling listeners; the listener API
  now returns a removal callable. One test expectation was
  corrected to HA semantics: an entity that has not written a
  state reads "unknown", not "unavailable".

- Session 5 (continued, T2): tests/behavior/test_services.py added,
  driving the FR-7 domain services and the suggest_calibration
  helper through the real service bus with a seeded SQLite store:
  lovelace_config response content, unknown config_entry_id
  refusal, export_csv under the config directory and the NFR-4
  absolute-path refusal, delete_data confirmation semantics, the
  retrain_ml short-history refusal, and suggest_calibration
  refusals plus a positive suggestion that stays unapplied.
  MANIFEST +1 row; TODO T2 checked.

- Session 5 (continued, T5/T6): T5 adds the ML zero-variance unit
  test (constant column, std fallback 1.0, training still
  converges). T6 turns the coverage report into a gate:
  --cov-fail-under on the CI coverage job and run-tests.sh stage 8,
  COVERAGE_FLOOR shared between the workflow env and the script
  default, spec NFR-2 amended to name the gate. The floor is
  calibrated against the measured total reported by the coverage
  job.

  T6 calibration: the coverage job measured 47% total (the
  HA-facing adapter modules are 0% by design in the unit-coverage
  job; they are exercised by the behaviour job), so the floor is
  set to 46, just under the measured value. TODO T6 checked.

Session close (session 5): PRs #12, #13 and #14 squash-merged
into main (bdd0f908, 4aacc6fe, ab313de3), each after a green
end-to-end check run on the branch head. The test-review TODO list
is fully delivered: entity behaviour tests (T1, which surfaced and
fixed three real runtime bugs: the non-boolean async_setup, the
un-awaited initial entity update, the broken on-remove listener
wiring), service behaviour tests (T2), the ML zero-variance unit
test (T5) and the enforced coverage gate at 46% (T6); T7 was the
review confirmation itself. Suite: 78 unit tests plus 21 behaviour
tests (6 flow, 6 entity, 9 service).

- Session 5 (follow-up, PR #10 reconciliation): the open PR #10
  (branch dev/behaviour-runtime) was a parallel attempt at T1/T2
  created before the PR #12/#13 deliveries; its failing behaviour
  job ran against the pre-fix integration (non-boolean async_setup,
  un-awaited initial entity update) and its test files duplicate
  the merged ones. Its two unique cases, the periodic refresh and
  the options-applied-after-reload tests, were added to the merged
  tests/behavior/test_entities.py; the branch is pushed back to
  main's state plus those tests so the PR merges cleanly and
  nothing of value is lost.

- Session 6 (services.yaml): the HA 2026.12 error popup reporting a
  failed services.yaml load (helpers/service.py) revealed the
  missing service description file: the integration registers five
  services but shipped only their translations. services.yaml added
  (names, descriptions, fields matching the registered schemas),
  spec AC7.2 amended, MANIFEST +1 row. Report-link check: the
  manifest already carries issue_tracker; HA attributes errors to
  the integration from the traceback/source path and uses it there,
  and there is no integration-side hook to redirect errors raised
  inside core helper code that only mention the integration in the
  message text - removing the error itself is the fix.

- Session 7 (issue triage, #16): the bug report of issue #16
  (Error setting up entry for open_window_detection,
  sqlite3.ProgrammingError from storage.get_meta) reproduces the
  threading contract violation: the store connection was created on
  an executor thread with the sqlite default check_same_thread=True
  and then used from other executor threads and the event loop.
  Fix: storage.py opens with check_same_thread=False and every
  HistoryStore method is serialized through a reentrant lock
  (decorator _locked). Regression tests in tests/test_storage.py:
  cross-thread round trip and 8-thread concurrent writes. Issue
  #15 (services.yaml) is fixed by PR #18 but has no regression test
  yet; that test follows in the next work item so the issue can be
  closed against it. CI debugging (diagnostic prints, since removed)
  traced the behaviour-job failure to a latent race in the periodic
  refresh test: HA 2026.10 runs interval jobs as background tasks
  which async_block_till_done ignores by default, so the test could
  read the entities before the tick published; the test now waits
  with wait_background_tasks=True. The tick itself was verified
  correct end to end (the teardown capture showed the full entity
  set published with the right values).

- Session 7 (continued, #15): issue #15 (the services.yaml load
  failure) was fixed by PR #18 but shipped without a regression
  test and stayed open. tests/behavior/test_service_descriptions.py
  adds two behaviour tests through the action-UI loader
  (async_get_all_descriptions): the five services must be described
  from the shipped services.yaml (removing or emptying the file
  reproduces the reported symptom and fails the test) and the
  described set cannot drift from the registered set. MANIFEST +1
  row; the PR body references the issue with a closing keyword so
  the merge closes it.
- Session 8 (README documentation links): the README mentioned
  docs/ALGORITHM.md, docs/LOVELACE.md and docs/SPECIFICATION.md as
  plain text (docs/HACS.md was the only linked doc), so a reader
  scanning the README could not reach them. The three references are
  now hyperlinks, and the lovelace_config service bullet points to
  the docs/LOVELACE.md walkthrough, which also explains that the
  comparison graph is YAML to paste onto a dashboard, not a screen
  the integration opens. Docs-only change: no tree change, MANIFEST
  untouched, no test surface.
