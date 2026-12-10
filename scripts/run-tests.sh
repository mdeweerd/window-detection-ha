#!/usr/bin/env bash
# run-tests.sh - one command, staged, local mirror of the CI test job.
#
# Stages:
#   1/8 harness selftest        (always, stdlib only)
#   2/8 harness structure check (always, stdlib only)
#   3/8 python syntax           (compileall, always)
#   4/8 unit tests, one process per test file (pytest when present,
#      otherwise the stdlib unittest runner - same test files)
#   5/8 ruff analysis           (skipped cleanly when ruff is absent;
#                                CI always has it)
#   6/8 Home Assistant import smoke (skipped cleanly when
#      homeassistant is not installed; CI runs it pinned)
#   7/8 HA behaviour tests      (config and options flows; skipped
#      cleanly when the HA test stack is absent; CI pins a matched
#      homeassistant + pytest-homeassistant-custom-component pair)
#   8/8 unit test coverage      (pytest-cov over the framework-free
#      core, enforced against COVERAGE_FLOOR; skipped cleanly when
#      pytest-cov is absent; CI runs it in the coverage job)
#
# Usage: bash scripts/run-tests.sh [--core-only]
#   --core-only: stages 1-4 only (host-independent checks).
# Environment:
#   TEST_TIMEOUT_S   overall timeout in seconds (default 600)
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TIMEOUT_S="${TEST_TIMEOUT_S:-600}"
# Minimum total line coverage stage 8 enforces (NFR-2 gate); keep
# in sync with COVERAGE_FLOOR in .github/workflows/test.yml.
COVERAGE_FLOOR="${COVERAGE_FLOOR:-90}"
CORE_ONLY=0
if [ "${1:-}" = "--core-only" ]; then CORE_ONLY=1; fi

log() { printf 'run-tests: %s\n' "$*"; }
die() { printf 'run-tests: ERROR: %s\n' "$*" >&2; exit 1; }

command -v python3 >/dev/null 2>&1 \
    || die "python3 not found. Install Python 3.12 or newer: https://www.python.org/downloads/"

log "stage 1/8: harness selftest"
python3 "${REPO_ROOT}/tools/window_detection_ha_check/harness.py" --selftest

log "stage 2/8: harness structure check"
python3 "${REPO_ROOT}/tools/window_detection_ha_check/harness.py" \
    --root "${REPO_ROOT}"

log "stage 3/8: python syntax"
python3 -m compileall -q "${REPO_ROOT}/custom_components" \
    "${REPO_ROOT}/tests" "${REPO_ROOT}/tools"

log "stage 4/8: unit tests (one process per test file)"
cd "${REPO_ROOT}"
failed=""
passed=0
if python3 -c "import pytest" >/dev/null 2>&1; then
    for file in tests/test_*.py; do
        name="$(basename "${file}")"
        log "  pytest ${name}"
        if python3 -m pytest -q --no-header "${file}"; then
            passed=$((passed + 1))
        else
            failed="${failed} ${name}"
        fi
    done
else
    log "  pytest not installed (pip install pytest); using unittest"
    for file in tests/test_*.py; do
        name="$(basename "${file}")"
        log "  unittest ${name}"
        if python3 -m unittest "tests.$(basename "${name}" .py)" \
            2>&1 | grep -q "^OK"; then
            passed=$((passed + 1))
        else
            failed="${failed} ${name}"
        fi
    done
fi
if [ -n "${failed}" ]; then
    die "failed test files:${failed}"
fi
log "  ${passed} test file(s) passed"

if [ "${CORE_ONLY}" = "1" ]; then
    log "core-only mode: stages 5-8 skipped, stages 1-4 green"
    exit 0
fi

log "stage 5/8: ruff analysis"
if python3 -m ruff --version >/dev/null 2>&1; then
    python3 -m ruff check custom_components tests tools
elif command -v ruff >/dev/null 2>&1; then
    ruff check custom_components tests tools
else
    log "  ruff not found (pip install ruff); the CI analyse job runs it"
fi

log "stage 6/8: Home Assistant import smoke"
if python3 -c "import homeassistant" >/dev/null 2>&1; then
    PYTHONPATH="${REPO_ROOT}" python3 - <<'PY'
import custom_components.open_window_detection as integration
from custom_components.open_window_detection import (
    binary_sensor, config_flow, sensor,
)
assert integration.DOMAIN == "open_window_detection"
print("run-tests: HA import smoke OK")
PY
else
    log "  homeassistant not installed; the CI platform job runs it"
fi

log "stage 7/8: HA behaviour tests (config and options flows)"
if python3 -c "import homeassistant, pytest_homeassistant_custom_component" \
    >/dev/null 2>&1; then
    PYTHONPATH="${REPO_ROOT}" python3 -m pytest -q \
        -o asyncio_mode=auto "${REPO_ROOT}/tests/behavior"
else
    log "  HA test stack not installed (pip install homeassistant"
    log "  pytest-homeassistant-custom-component); the CI behaviour"
    log "  job runs them pinned"
fi

log "stage 8/8: unit test coverage (framework-free core)"
if python3 -c "import pytest_cov" >/dev/null 2>&1; then
    cd "${REPO_ROOT}"
    python3 -m pytest -q --no-header \
        --cov="${REPO_ROOT}/custom_components/open_window_detection" \
        --cov-report=term-missing \
        --cov-fail-under="${COVERAGE_FLOOR}" \
        tests/test_*.py
else
    log "  pytest-cov not installed (pip install pytest-cov); the"
    log "  CI coverage job reports it"
fi

log "all stages green"
