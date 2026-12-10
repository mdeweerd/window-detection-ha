# Comparing the three sources on one graph (FR-4)

The integration proposes a Lovelace chart comparing:

1. the measured window contact sensor (when configured),
2. the algorithm prediction (probability + binary state),
3. the machine-learning prediction (probability + binary state,
   once a model is trained).

## The easy way: the lovelace_config service

Developer Tools, Actions (Services):

```yaml
action: open_window_detection.lovelace_config
```

The response data (`response.yaml`) contains the ready-to-paste
configuration for your entry's entity ids. With more than one entry,
pass `config_entry_id`.

## Option A: apexcharts-card

Requires the
[apexcharts-card](https://github.com/RomRider/apexcharts-card)
custom card (HACS: "apexcharts-card"). Example for an entry named
"Living room":

```yaml
type: custom:apexcharts-card
header:
  title: "Living room"
  show: true
graph_span: 24h
yaxis:
  - id: binary
    min: -0.1
    max: 1.1
    apex_config:
      tickAmount: 2
  - id: p
    min: 0
    max: 100
    opposite: true
    decimals: 0
series:
  - entity: "binary_sensor.living_room_window"
    name: Measured window
    type: step
    stroke_width: 2
    color: "#44739e"
  - entity: "sensor.living_room_algorithm_probability"
    name: Algorithm probability
    type: line
    stroke_width: 2
    color: "#e0b400"
    yaxis_id: p
  - entity: "sensor.living_room_ml_probability"
    name: ML probability
    type: line
    stroke_width: 2
    color: "#e54545"
    yaxis_id: p
  - entity: "binary_sensor.living_room_algorithm"
    name: Algorithm window open
    type: step
    stroke_width: 2
    curve: stepline
    color: "#e0b400"
  - entity: "binary_sensor.living_room_ml"
    name: ML window open
    type: step
    stroke_width: 2
    color: "#e54545"
```

The probabilities ride the right axis (0-100%), the binary states the
left axis. Both binary sensors use the same hysteresis thresholds as
their probability sensors (FR-1 AC1.1), so a step change marks the
moment a threshold was crossed.

## Option B: native history card (no custom resources)

```yaml
type: history-graph
title: "Living room"
hours_to_show: 24
entities:
  - "binary_sensor.living_room_window"
 - "binary_sensor.living_room_algorithm"
  - "binary_sensor.living_room_ml"
```


## Historical analysis beyond 10 days

The HA recorder purses its database on its own schedule; the
integration's history is stored separately and never deleted by
default (FR-5). For long-period analysis, export it:

```yaml
action: open_window_detection.export_csv
data:
  path: open_window_detection_history.csv
```

The file lands under the Home Assistant config directory and can be
graphed in any spreadsheet tool: columns ts, indoor, outdoor,
humidity, trm, tcomf, p_algo, algo_open, p_ml, ml_open, ref_open.
