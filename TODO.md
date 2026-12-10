# TODO (steps in progress only)

Purged when done; completed work lives in the git history and in
docs/action-log.md. Anything not yet actionable goes to the issue
tracker.

- [x] Phase 0: scaffolding, specification, plan, harness, CI, templates.
- [x] Phase 1: algorithm core (FR-1) and entity layer, with tests.
- [x] Phase 2: durable SQLite storage (FR-5), with tests.
- [x] Phase 3: comparison metrics vs measured sensor (FR-2), with tests.
- [x] Phase 4: machine-learning predictor (FR-3), with tests.
- [x] Phase 5: graph proposal and services (FR-4, FR-7), with tests.
- [x] Phase 6: calibration helper (FR-8), with tests.
- [x] Phase 7: Home Assistant behaviour tests (config and options flows).
- [x] Phase 8: humidity-aware variant (FR-9), with tests.
- [x] Phase 9: HACS listing preparation (no publication).

Phase 10 (test strategy review, session 4 - the four gaps found):

- [x] T1: Entity-level behaviour tests for the FR-6/FR-7 runtime
  contract (AC6.2 entities created, AC6.3 throttled event-driven
  update and periodic refresh, AC6.4 startup restore from the stored
  sample, AC6.5 unload removes the entities, AC7.3 invalid source
  keeps the previous state, options applied after a reload).
- [x] T2: Behaviour tests for the FR-7 services (lovelace_config
  response, export_csv happy path and path-validation refusal,
  delete_data requires confirm, retrain_ml, and the
  suggest_calibration response with its refusal reasons).
- [x] T3: CI coverage job over the framework-free core - the
  acceptance summary already promises coverage but no job measures
  it; report per file in the job log.
- [x] T4: Algorithm invariant tests: probability in (0, 1),
  monotone in the departure, RunningMean bounded by the observation
  extremes, hysteresis consistency over a seeded random walk.

Session 5 review pass (test case audit, building on phase 10):

- [x] T5: ML zero-variance feature: unit test that a constant
  feature column (variance 0) falls back to std 1.0 and training
  still converges instead of dividing by zero (ml.py).
- [x] T6: Coverage floor is not enforced: the coverage job reports
  but never fails. Add --cov-fail-under to the CI coverage job and
  to run-tests.sh stage 8, calibrated just under the measured
  value so NFR-2 becomes a gate, not a report.
- [x] T7: Review confirmed the existing unit suites still match
  their ACs (AC1.5, AC2.3, AC3.5, AC5.5, AC8.2): equation tests
  against independent values, refusal paths, migration, retention,
  replay; no regression found in the audit, only the runtime-layer
  gaps above.

Session 7 (issue triage, #15 and #16):

- [x] T8: Issue #16 (sqlite3.ProgrammingError on setup): the store
  connection is created on an executor thread and then used from
  other executor threads and the event loop. storage.py now opens
  the connection with check_same_thread=False and serializes every
  method through an RLock; regression tests cover a cross-thread
  read/write round trip and 8 concurrent writer threads.
- [x] T9: Issue #15 (services.yaml load failure): regression
  behaviour tests calling the same loader as the action UI
  (async_get_all_descriptions) and asserting the five services are
  described from the shipped services.yaml, plus a drift check
  between the described and registered service sets.
