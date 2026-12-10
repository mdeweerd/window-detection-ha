"""Test package: loads the framework-free core modules without
Home Assistant (NFR-1, NFR-2).

The integration package `custom_components.open_window_detection`
imports homeassistant in its ``__init__``; the framework-free modules
(algorithm, storage, comparison, ml, lovelace, models) import only
the standard library. The tests import them through the synthetic
package ``owd_core`` so they run on any host with plain Python, and
under pytest unchanged.
"""

import importlib
import sys
import types
from pathlib import Path

_CORE_DIR = (Path(__file__).resolve().parents[1]
             / "custom_components" / "open_window_detection")

if "owd_core" not in sys.modules:
    _package = types.ModuleType("owd_core")
    _package.__path__ = [str(_CORE_DIR)]
    sys.modules["owd_core"] = _package


def load(module_name: str):
    """Import a framework-free core module as owd_core.<name>."""
    return importlib.import_module(f"owd_core.{module_name}")
