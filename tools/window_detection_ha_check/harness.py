#!/usr/bin/env python3
"""Structural harness for window-detection-ha.

Checks the committed structure without the platform:

  manifest  MANIFEST.md lists every file of the repository as a
            table (always runs)
  project   integration structure: manifest.json, translations,
            python syntax, required files; runs whenever the
            custom component exists

Platform semantics (Home Assistant behaviour, wiring) stay with the
Home Assistant test job and the unit tests. A tree change without
its MANIFEST.md edit fails. Usage:
  python3 tools/window_detection_ha_check/harness.py [--root DIR]
  python3 tools/window_detection_ha_check/harness.py --selftest
"""

import argparse
import json
import py_compile
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", ".pytest_cache",
             ".ruff_cache"}
MANIFEST_ROW_RE = re.compile(r"^\|\s*`([^`]+)`")

INTEGRATION_DIR = "custom_components/open_window_detection"
REQUIRED_FILES = (
    "docs/SPECIFICATION.md",
    "PLAN.md",
    "TODO.md",
    "MANIFEST.md",
    "build.sh",
    "scripts/run-tests.sh",
    "tools/window_detection_ha_check/harness.py",
    "custom_components/open_window_detection/manifest.json",
    "custom_components/open_window_detection/strings.json",
    "custom_components/open_window_detection/translations/en.json",
    ".github/workflows/lint.yml",
    ".github/workflows/analyse.yml",
    ".github/workflows/test.yml",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/config.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml",
    ".github/pull_request_template.md",
    "hacs.json",
)

REQUIRED_MANIFEST_KEYS = (
    "domain",
    "name",
    "codeowners",
    "documentation",
    "iot_class",
    "requirements",
    "version",
)

# HACS repository manifest (docs/HACS.md); the keys HACS validates
# plus the HA version floor we test against in CI.
REQUIRED_HACS_JSON_KEYS = (
    "name",
    "homeassistant",
)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def walk_files(root: Path) -> list:
    """Every file under root, excluding build and cache directories."""
    out = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and not any(
            part in SKIP_DIRS for part in p.relative_to(root).parts
        ):
            out.append(p)
    return out


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def check_manifest(root: Path) -> tuple:
    """MANIFEST.md lists every file of the tree. Runs in every phase."""
    info: list = []
    problems: list = []
    mf = root / "MANIFEST.md"
    if not mf.is_file():
        problems.append(
            "manifest: no MANIFEST.md at the root "
            "(one table row per file: backticked path, "
            "short description)")
        return info, problems
    listed = []
    for line in read_text(mf).splitlines():
        m = MANIFEST_ROW_RE.match(line.strip())
        if m:
            listed.append(m.group(1))
    actual = [p.relative_to(root).as_posix() for p in walk_files(root)]
    missing = [a for a in actual if a not in listed]
    ghosts = [e for e in listed if e not in actual]
    for a in missing:
        problems.append(f"manifest: {a} not listed in MANIFEST.md")
    for g in ghosts:
        problems.append(
            f"manifest: MANIFEST.md lists {g}, which does not exist")
    info.append(f"manifest: {len(actual) - len(missing)}/{len(actual)}"
                f" file(s) listed, {len(ghosts)} ghost entry(ies)")
    return info, problems


def _check_json(path: Path, info: list, problems: list) -> dict:
    try:
        return json.loads(read_text(path))
    except json.JSONDecodeError as err:
        problems.append(f"project: {path} is not valid JSON: {err}")
        return {}


def check_project(root: Path) -> tuple:
    """Project-specific checks; skip cleanly until the artifact
    exists."""
    info: list = []
    problems: list = []
    integration = root / INTEGRATION_DIR
    if not integration.is_dir():
        info.append("no custom component: project checks skipped"
                    " (PLAN.md phase 0)")
        return info, problems

    for required in REQUIRED_FILES:
        if not (root / required).is_file():
            problems.append(f"project: missing required file {required}")
    if problems:
        return info, problems

    manifest = _check_json(
        integration / "manifest.json", info, problems)
    for key in REQUIRED_MANIFEST_KEYS:
        if key not in manifest:
            problems.append(
                f"project: manifest.json misses key {key!r}")
    _check_json(integration / "strings.json", info, problems)
    _check_json(integration / "translations/en.json", info, problems)

    hacs = _check_json(root / "hacs.json", info, problems)
    for key in REQUIRED_HACS_JSON_KEYS:
        if key not in hacs:
            problems.append(
                f"project: hacs.json misses key {key!r}")

    for path in sorted(integration.rglob("*.py")):
        try:
            py_compile.compile(str(path), doraise=True,
                              optimize=-1)
        except py_compile.PyCompileError as err:
            problems.append(f"project: {path} does not compile: {err}")
    for path in sorted((root / "tests").glob("*.py")):
        try:
            py_compile.compile(str(path), doraise=True,
                              optimize=-1)
        except py_compile.PyCompileError as err:
            problems.append(f"project: {path} does not compile: {err}")
    info.append(f"project: {integration} structure OK")
    return info, problems


def run_checks(root: Path) -> tuple:
    info, problems = check_manifest(root)
    i2, p2 = check_project(root)
    return info + i2, problems + p2


def selftest() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "src").mkdir(parents=True)
        (root / "src/a.txt").write_text("a", encoding="utf-8")
        (root / "MANIFEST.md").write_text(
            "# MANIFEST\n\n"
            "| File | Role |\n"
            "| ---- | ---- |\n"
            "| `MANIFEST.md` | manifest. |\n"
            "| `src/a.txt` | file a. |\n", encoding="utf-8")
        _, problems = run_checks(root)
        assert not problems, f"clean fixture must pass, got {problems}"

        (root / "src/b.txt").write_text("b", encoding="utf-8")
        _, problems = run_checks(root)
        assert any("b.txt not listed" in p for p in problems), problems

        (root / "src/b.txt").unlink()
        mf = root / "MANIFEST.md"
        mf.write_text(mf.read_text(encoding="utf-8")
                      + "| `gone.txt` | ghost |\n", encoding="utf-8")
        _, problems = run_checks(root)
        assert any("gone.txt" in p for p in problems), problems

    print("harness.py: selftest OK")


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(
        description="Structural checks (manifest coverage first).")
    ap.add_argument("--root", default=str(repo_root()),
                    help="repository root (default: auto-detected)")
    ap.add_argument("--selftest", action="store_true",
                    help="run the built-in asserts and exit")
    args = ap.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    info, problems = run_checks(Path(args.root).resolve())
    for line in info:
        print(f"harness: {line}")
    for p in problems:
        print(f"harness: ERROR: {p}", file=sys.stderr)
    if problems:
        print(f"harness: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print("harness: checks OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
