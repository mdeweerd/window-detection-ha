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

Session 4 (continued): T1 and T2 delivered (runtime behaviour
tests). tests/behavior/test_entities.py pins the FR-6 runtime
contract through the real entity machinery: entity creation and
states from a config entry (AC6.2), ML/agreement entities with a
window sensor and the unavailability reason, startup restore from
the stored sample and running-mean fold-in (AC6.4), event
throttling plus periodic refresh (AC6.3), invalid-source state
keeping (AC7.3), options applied after a reload, and entity
removal on unload (AC6.5). tests/behavior/test_services.py pins
the FR-7 services: lovelace_config response content and
entry auto-selection, unknown entry refusal, export_csv happy
path and NFR-4 path refusal, delete_data confirm rule and wipe,
retrain_ml without a window sensor. Each test uses its own
storage_dir option for database isolation. While landing them,
the first behaviour runs caught a real FR-6 bug the unit suite
could not see: the component-level async_setup returned None, so
Home Assistant 2026.10 refused to set the integration up ("did
not return boolean if setup was successful") and every entry
setup failed; fixed by returning True. The same runs exposed two
more entity-level bugs: async_added_to_hass called the async
_async_update coroutine without awaiting it (no initial state
after a restart, RuntimeWarning) and passed the None return of
async_add_listener to async_on_remove (TypeError while removing
an entity); both fixed in binary_sensor.py and sensor.py with an
awaited first refresh and a partial(async_remove_listener)
remove callback. The comparison test then showed that Home
Assistant 2026.10 stores no extra state attributes for
unavailable entities (only device_class and friendly_name
survive), so the AC3.2 "unavailable with a reason attribute"
wording is not satisfiable on the pinned stack: spec AC3.2
amended (the reason is pinned at the coordinator state, the
entity property stays for the trained case). The failure
diagnostics
added on the way (annotations widened to the last 120 log lines,
-x --tb=short, issues: write for the PR failure comment) stay in
the behaviour job. MANIFEST +2 rows, TODO T1/T2 ticked, PLAN
Done entries appended. Security pass: tests, the one-line
async_setup fix, CI and docs.
Follow-up rounds of the same behaviour job traced the options
reload test to two more integration facts. First, the entity
contract: a fresh hysteresis carries no decision and the binary
reports undecided as unavailable, so an in-band reading right
after a reload left the binary unavailable; the coordinator now
continues the hysteresis decision from the last stored sample
(AC6.4 amended) and the reload test pins it with an in-band
46.85 % reading. Second, a real FR-1 bug: the threshold options
(threshold_open, threshold_close) were only displayed as entity
attributes but never fed into the hysteresis, which always used
the hardcoded 0.55/0.45 defaults; the coordinator now builds
both hystereses from the configured options and the new
test_threshold_options_decide pins the wiring (0.4/0.3 decide
"on" where the defaults would stay undecided). The temporary
diagnostic assertions used to trace this were replaced by the
final tests.
The unload test surfaced one more Home Assistant 2026.10
stack fact: unloading a config entry does not delete the
states of registered entities, it leaves them unavailable
with a restored flag, so AC6.5 was re-worded ("off duty"
instead of vanishing states) and the test asserts the
entities are gone or unavailable after unload.
