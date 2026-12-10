# window-detection-ha

Home Assistant custom integration that detects an open window from
temperature measurements, implementing the research paper:

> Hom B. Rijal, Michael A. Humphreys, J. Fergus Nicol,
> "Development of a window opening algorithm based on adaptive thermal
> comfort to predict occupant behavior in Japanese dwellings",
> Japan Architectural Review, 2018.
> doi:10.1002/2475-8876.12043

The paper was proposed for Home Assistant in
[dolezsa/thermal_comfort#143](https://github.com/dolezsa/thermal_comfort/issues/143)
("Window Open/Closed detection", closed as out of scope for the
thermal_comfort integration). This project implements it, plus the
comparison and learning features requested there.

## Features

- Algorithm detection (FR-1): window-open probability from the
  adaptive-comfort equations of the paper
  ([docs/ALGORITHM.md](docs/ALGORITHM.md)), with threshold
  hysteresis and three selectable predictors.
- Comparison with reality (FR-2): when a window contact sensor is
  configured, accuracy/precision/recall/F1 metrics compare the
  prediction against the measurement.
- Machine learning (FR-3): a dependency-free logistic regression
  trains on the stored history against the measured sensor and adds a
  second, home-specific predictor.
- Comparison graph (FR-4): a ready-to-paste Lovelace chart proposes
  the three sources side by side
  ([docs/LOVELACE.md](docs/LOVELACE.md), and the `lovelace_config`
  service).
- Durable history (FR-5): all samples live in the integration's own
  SQLite database at a user-selectable location, separate from the
  Home Assistant recorder. Nothing is deleted by default
  (retention 0 = keep forever); restart, reload and upgrade never
  lose data.

The specification is
[docs/SPECIFICATION.md](docs/SPECIFICATION.md).

## Installation

Manual (no HACS required): copy `custom_components/open_window_detection/`
into the `custom_components/` directory of your Home Assistant
configuration and restart Home Assistant.

HACS (custom repository): Settings, HACS, Custom repositories, add
`mdeweerd/window-detection-ha` with type Integration, then install
Open Window Detection from the HACS store. A default HACS listing is
prepared but not submitted yet; the owner checklist for the
publication day is [docs/HACS.md](docs/HACS.md).

Requirements: Home Assistant 2026.10 or newer (the versions the CI
tests against). The integration has no
Python dependencies.

## Configuration

Settings, Devices and Services, Add integration, Open Window
Detection:

- Indoor temperature sensor (required)
- Outdoor temperature sensor (required)
- Humidity sensor (optional)
- Window contact sensor (optional; enables comparison, metrics and
  machine learning)

Options: predictor (comfort departure, indoor, outdoor), open/close
probability thresholds, humidity sensitivity (house extension, K per
10 %RH around 50 %RH; 0 keeps the paper equations), storage
directory, retention days, scan interval, ML minimum samples and
retrain interval.

## Entities (per entry)

- `binary_sensor.<name>_algorithm`: window open as predicted by the
  Rijal algorithm
- `sensor.<name>_algorithm_probability`: algorithm probability (%)
- `sensor.<name>_comfort_temperature`, `sensor.<name>_running_mean`:
  diagnostics (Tc, Trm)
- With a window sensor: `sensor.<name>_agreement` (accuracy over 24 h,
  all metrics in the attributes), `binary_sensor.<name>_ml`,
  `sensor.<name>_ml_probability` (once a model is trained)

## Services

- `open_window_detection.lovelace_config`: returns the comparison
  graph YAML for the entry; the
  [docs/LOVELACE.md](docs/LOVELACE.md) walkthrough explains how to
  paste it onto a dashboard
- `open_window_detection.export_csv`: writes the full stored history
  to a CSV file under the config directory
- `open_window_detection.delete_data`: deletes all samples and models
  of one entry (requires `confirm: true`)
- `open_window_detection.retrain_ml`: trains the model now
- `open_window_detection.suggest_calibration`: replays the stored
  history and returns the best predictor and thresholds (not
  applied)

## Development

```sh
bash build.sh          # harness + unit tests (any host, stdlib only)
pip install pytest ruff  # optional, richer local run
bash build.sh
```

CI (GitHub Actions): lint (harness, syntax, pre-commit), analyse
(ruff), tests (one process per test file), and a Home Assistant
import smoke against the pinned version. The issue tracker enforces a
reporting contract (see `.github/ISSUE_TEMPLATE/`); an AI analysis
workflow answers new reports when the `MISTRAL_API_KEY` repository
secret is set.

## License

MIT (see LICENSE).
