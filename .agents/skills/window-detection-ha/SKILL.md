---
name: window-detection-ha
description: Working conventions for window-detection-ha (Home
  Assistant custom integration open_window_detection implementing the
  Rijal 2018 adaptive-comfort window-opening algorithm). Load before
  any work on this repository: specification location, action log,
  TODO.md and PLAN.md discipline, git through the clone or the
  repository hosting API/connector, issues/work items, and sub-agent
  usage.
---

# Working conventions for window-detection-ha

Load and follow this file before touching anything in this
repository.

## Locations

- Specification (single source of truth): docs/SPECIFICATION.md.
  Never build a feature that is not in it; when the scope changes,
  update it in the same commit as the code that implements the
  change, with the FR number in the commit message.
- Plan and phasing: PLAN.md, with a short "Done" paragraph appended
  under each item as it is delivered.
- Steps in progress only: TODO.md. Update after each completed step,
  not at the end of a session; purge once done. Anything not yet
  actionable goes to the issue tracker, not TODO.
- File manifest: MANIFEST.md at the root, a Markdown table with one
  row per file (backticked path, short description), updated in the
  same commit as any file addition, deletion or move, and never
  formatted by mdformat or any Markdown formatter (the harness
  parses the table rows). The harness
  (tools/window_detection_ha_check/harness.py) fails on drift; the
  CI lint job runs it after the selftest.
- Local tooling: tools/window_detection_ha_check/harness.py
  (structural harness; `--selftest` then the real run), and
  scripts/run-tests.sh (staged local test launcher; env
  TEST_TIMEOUT_S; `--core-only` for the host-independent checks).
- Action log: docs/action-log.md.
- CI: .github/workflows/lint.yml (harness, syntax, pre-commit),
  .github/workflows/analyse.yml (ruff), .github/workflows/test.yml
  (unit tests one process per file, HA import smoke),
  .github/workflows/ai-analysis.yml (tracker followup; needs the
  MISTRAL_API_KEY repository secret).
- The algorithm equations and their provenance: docs/ALGORITHM.md;
  the constants live in
  custom_components/open_window_detection/algorithm.py only (NFR-8).

## Pinned references

- Analysis and unit tests: any Python 3.12+ (stdlib only).
- Home Assistant platform smoke: homeassistant 2026.12.0 (exact
  release, CI test job); manifest minimum 2024.1.
- CI: pytest and ruff as pinned in .github/workflows (test.yml,
  analyse.yml); pre-commit hooks pinned in
  .pre-commit-config.yaml.
- Unit tests run without homeassistant installed: they import the
  framework-free modules through the synthetic owd_core package
  (tests/__init__.py); the HA-facing modules are smoke-tested in CI.

## Commit discipline

- Factual commit messages. When work happens outside a developer
  clone (agent environment), record it through the repository
  hosting API or connector, and verify the pushed content byte for
  byte after every push (the blob SHA the host reports must equal the
  locally computed git blob hash of the file). All repository
  content is text pushed as UTF-8 strings; after each push batch,
  get_file_contents must report the same SHA as
  `{ printf 'blob %s\0' "$(wc -c < file)"; cat file; } | sha1sum`.
- Never leave completed work uncommitted "because it is only
  documentation": specification, plan, TODO and code all land in
  commits.
- Build and push in the same turn: when a change involves a build,
  run the build and push its output in the same turn as the change
  itself.

## Repo hygiene (.gitignore)

- Anything a local run generates is ignored already (__pycache__,
  .pytest_cache, .ruff_cache, .venv, sqlite .db/.db-wal/.db-shm,
  editor swap files). The check: a full `bash build.sh` leaves
  `git status` clean; an untracked residue means the .gitignore
  entry is missing.

## Action log

- One entry per session (date, actor, goal, actions, files and
  objects touched, decisions, open questions, next step) appended to
  docs/action-log.md. Append only: never rewrite or delete past
  entries. Update the log at the end of each session, and after each
  phase when a session spans phases. Deviation from the parent skill
  (wiki page outside the repository): GitHub exposes no wiki API
  through the push connector this project uses, so the log lives in
  docs/action-log.md; moving it to the wiki is allowed when a wiki
  route exists.

## Issues / work items

- Any problem or task not tracked in TODO.md or PLAN.md becomes an
  issue with a short factual title and labels (bug, feature, spec,
  infra, security, question). When picked up, mirror it in TODO.md
  and reference the issue number in commits. A security finding is
  an issue with the security label, never a code comment that
  silently documents a weakness.
- The tracker enforces the reporting contract (.github/ISSUE_TEMPLATE
  forms): telegraphic, minimal reproduction first, no speculation,
  proposed solution with pinned permalinks.

## Sub-agents

- Bounded written objectives (files, sections, checks); each
  sub-agent follows these same conventions and the main agent
  consolidates, commits and writes the action log entry; the action
  log states which sub-agent produced what.

## Development constraints (quick reference)

- The framework-free modules (algorithm, storage, comparison, ml,
  lovelace, models) import the standard library only; they never
  import homeassistant (NFR-1).
- The Rijal constants live in algorithm.py, referenced by paper
  equation; no inlined copy anywhere else (NFR-8).
- Every user-visible string lives in strings.json and
  translations/en.json (AC7.2).
- Nothing deletes stored samples: retention 0 is the default, the
  delete_data service requires confirm: true, migrations are
  additive only (FR-5).
- Source values are validated (finite, physical bounds) before they
  enter the pipeline; invalid values keep the previous state
  (NFR-4, AC7.3).
- The export path of export_csv must resolve under the HA config
  directory (NFR-4).
- Every tree change ships with its MANIFEST.md edit in the same
  commit; run the harness before every push.
- New behavior arrives with a test that fails without it (NFR-2).

## Definition of done

- The specification, plan and TODO exist and are committed; the
  pipeline is green end to end (lint, pre-commit, analysis, tests)
  on every run; the work is committed and pushed, TODO purged, the
  action log entry appended; and follow-up work is in TODO.md, in
  PLAN.md, or filed as an issue.
- The file manifest matches the tree: every file added, deleted or
  moved in the change has its MANIFEST.md edit in the same commit,
  and the harness manifest coverage check passes.
- The tests of the delivered change ran with the task: the new or
  changed behavior is covered by a test that fails without it, the
  full local test run passes, and the CI tests are green.
- The security audit of the delivered surface ran with the task:
  what it exposes, who may reach it, who must not (verified as a
  failing forbidden case), inputs validated, outputs escaped, data
  isolated. Its findings are a fix or a tracked issue.
