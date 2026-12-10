#!/usr/bin/env bash
# build.sh - local build: the same script as the CI jobs.
#
# Mirrors, in one command, what the CI pipeline runs:
#   - the lint job (harness selftest + structure + syntax)
#   - the test job (unit tests, one process per test file)
#   - the analyse job (ruff) when ruff is installed
#   - the HA platform smoke when homeassistant is installed
#
# Usage: bash build.sh [extra args of scripts/run-tests.sh]
set -u
cd "$(dirname "$0")" || exit 1
exec bash scripts/run-tests.sh "$@"
