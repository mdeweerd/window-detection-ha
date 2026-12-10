# The algorithm: Rijal, Humphreys and Nicol (2018)

Provenance of every constant used by
`custom_components/open_window_detection/algorithm.py`. The paper is
open access (CC BY-NC-ND):
doi:10.1002/2475-8876.12043, Japan Architectural Review, 2018.
It was proposed for Home Assistant in
[dolezsa/thermal_comfort#143](https://github.com/dolezsa/thermal_comfort/issues/143).

## Equations implemented

Comfort temperature from the running mean outdoor temperature
(paper Eq. 4, free-running mode, all rooms):

    Tc = 0.481 * Trm + 14.3          (R2 = 0.70, n = 25054)

`Trm` is the exponentially weighted running mean of the outdoor
temperature with alpha = 0.80 (paper Fig. 9, EN 16798-1 style):

    Trm_new = (1 - alpha) * To + alpha * Trm_previous

Window-open probability from the temperature departure from the
comfort temperature, `Dt = Ti - Tc` (paper Table 6, adjusted
regression on grouped records):

    logit(p) = 2.020 * Dt - 0.5      (centerline)

The paper's deadband of window opening is 1.8 K either side of the
centerline:

    logit(p) = 2.020 * (Dt - 1.8) - 0.5
    logit(p) = 2.020 * (Dt + 1.8) - 0.5

The centerline passes through the grouped means (Dt_m = -0.1,
logit_m = -0.6937), which gives c = logitm - 2.020 * Dtm = -0.5.

Probability from the logit (paper Eq. 2/3):

    p = e^logit / (1 + e^logit)

Alternative direct predictors (paper Eq. 10 and 11, free-running
mode, all rooms), selectable in options:

    logit(p) = 0.349 * Ti - 9.2     (indoor air temperature)
    logit(p) = 0.241 * To - 5.6     (outdoor air temperature)

## Application to detection

The paper predicts occupant window-opening behaviour; this
integration uses the same relations to detect the likely window
state from the thermal environment:

- `p` is exposed as a probability sensor (FR-1 AC1.2);
- a binary sensor applies open/close probability thresholds with
  hysteresis (FR-1 AC1.1), defaults 0.55 / 0.45;
- the deadband is exposed as a diagnostic (`within_deadband`) for
  calibration.

## Scope notes (from the paper)

- The relations hold for the free-running (FR) mode: in the heating
  and cooling modes windows were (almost) never open in the data.
- The paper models temperature only and names humidity, air
  quality, noise and social factors as unmodeled influences.
  The optional humidity shift (FR-9) is a house extension, not a
  paper equation: with `humidity_sensitivity` s (K per 10 %RH
  around a 50 %RH midpoint) the comfort temperature becomes
  `Tc' = Tc + s * (RH - 50) / 10`, only for the comfort_departure
  predictor; the default 0 keeps the paper result bit-identical
  and the calibration replay (FR-8) never applies it. The
  extension constants are labeled as house constants in
  `algorithm.py`.
- The coefficients come from Japanese dwellings; the ML predictor
  (FR-3) exists precisely to adapt the detection to the actual home
  once a window sensor provides ground truth.
