# MANIFEST

One table row per file (backticked path, short description).
Updated in the same commit as any file addition, deletion or move
(enforced by the harness: tools/window_detection_ha_check/harness.py).
The table is machine-parsed by the harness and hand-maintained:
exclude this file from mdformat and any other Markdown formatter.

| File | Role |
| ---- | ---- |
| `.agents/skills/window-detection-ha/SKILL.md` | working conventions for this repository (load before any work). |
| `.github/ISSUE_TEMPLATE/bug_report.yml` | bug report form carrying the reporting contract. |
| `.github/ISSUE_TEMPLATE/config.yml` | blank issues stay open. |
| `.github/ISSUE_TEMPLATE/feature_request.yml` | feature request form (demonstrated use case required). |
| `.github/pull_request_template.md` | pull request contract (what/why, reproduction, change, tests). |
| `.github/workflows/ai-analysis.yml` | AI analysis followup on new or edited issues and PRs (needs the MISTRAL_API_KEY secret). |
| `.github/workflows/analyse.yml` | ruff analysis job (E, F, W). |
| `.github/workflows/lint.yml` | lint job (harness selftest and coverage, syntax, pre-commit). |
| `.github/workflows/test.yml` | test job (unit tests one process per file, Home Assistant import smoke). |
| `.gitignore` | ignores local run artifacts (caches, venv, sqlite databases). |
| `.pre-commit-config.yaml` | mechanical pre-commit hooks only. |
| `LICENSE` | MIT. |
| `MANIFEST.md` | this file manifest. |
| `PLAN.md` | phased plan over the FRs, with Done paragraphs. |
| `README.md` | project overview, installation, entities, services, development. |
| `TODO.md` | steps in progress only. |
| `build.sh` | local mirror of the CI run (delegates to scripts/run-tests.sh). |
| `custom_components/open_window_detection/__init__.py` | HA wiring: coordinator, setup/unload, domain services. |
| `custom_components/open_window_detection/algorithm.py` | Rijal et al. (2018) equations (framework-free). |
| `custom_components/open_window_detection/binary_sensor.py` | algorithm and ML binary sensors. |
| `custom_components/open_window_detection/calibration.py` | predictor and threshold suggestions from the stored history (framework-free). |
| `custom_components/open_window_detection/comparison.py` | confusion counts and agreement metrics (framework-free). |
| `custom_components/open_window_detection/config_flow.py` | config flow and options flow. |
| `custom_components/open_window_detection/const.py` | domain constants, config keys, defaults, bounds. |
| `custom_components/open_window_detection/lovelace.py` | three-source comparison chart generator (framework-free). |
| `custom_components/open_window_detection/manifest.json` | Home Assistant integration manifest. |
| `custom_components/open_window_detection/ml.py` | dependency-free logistic regression (framework-free). |
| `custom_components/open_window_detection/models.py` | Sample and MlModel dataclasses (framework-free). |
| `custom_components/open_window_detection/sensor.py` | probability, diagnostic and agreement sensors. |
| `custom_components/open_window_detection/services.yaml` | service descriptions for the action UI (FR-7/FR-8), same text as the translations. |
| `custom_components/open_window_detection/storage.py` | durable SQLite history store (framework-free). |
| `custom_components/open_window_detection/strings.json` | integration strings (config, options, services). |
| `custom_components/open_window_detection/translations/en.json` | English translations (same content as strings.json). |
| `docs/ALGORITHM.md` | provenance of every algorithm constant (paper equations). |
| `docs/HACS.md` | HACS listing preparation and the owner-only publication checklist. |
| `docs/LOVELACE.md` | the three-source comparison graph proposal and the CSV export. |
| `docs/SPECIFICATION.md` | the specification (single source of truth). |
| `docs/action-log.md` | append-only session log (one entry per session). |
| `hacs.json` | HACS repository manifest (name, render_readme, HA version floor). |
| `pyproject.toml` | pytest and ruff configuration. |
| `scripts/run-tests.sh` | staged local test launcher (mirror of the CI jobs). |
| `tests/__init__.py` | test package: loads the framework-free core without Home Assistant (owd_core). |
| `tests/behavior/__init__.py` | behaviour test package: needs the real Home Assistant test stack (NFR-2). |
| `tests/behavior/test_entities.py` | FR-6 runtime behaviour tests (entities, restore, throttle, periodic refresh, options reload, unload, invalid sources). |
| `tests/behavior/test_flows.py` | FR-6 flow behaviour tests (entry creation, window-sensor rule, options validation). |
| `tests/behavior/test_service_descriptions.py` | issue #15 regression tests: the five service descriptions load from services.yaml through the action-UI loader. |
| `tests/behavior/test_services.py` | FR-7/FR-8 service behaviour tests (Lovelace config, CSV export confinement, delete confirmation, retrain, calibration refusals and suggestion). |
| `tests/test_algorithm.py` | FR-1 tests (equations, running mean, hysteresis, deadband). |
| `tests/test_calibration.py` | FR-8 tests (replay, ranking, refusal cases). |
| `tests/test_comparison.py` | FR-2 tests (confusion, metrics, edge cases). |
| `tests/test_lovelace.py` | FR-4 tests (chart generator content, escaping). |
| `tests/test_ml.py` | FR-3 tests (training, refusal cases, persistence round-trip). |
| `tests/test_storage.py` | FR-5 tests (round-trip, retention, migration, export, delete). |
| `tools/window_detection_ha_check/harness.py` | structural harness (manifest coverage, integration structure, selftest). |
