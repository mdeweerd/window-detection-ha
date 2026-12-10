"""Behaviour tests run against a real Home Assistant test stack.

Unlike the framework-free unit tests under ``tests/`` (NFR-1), the
modules in this package import ``homeassistant`` and need
``pytest-homeassistant-custom-component`` installed (NFR-2); the
CI behaviour job pins both to a matching pair and runs them with
``pytest -o asyncio_mode=auto``.  ``scripts/run-tests.sh`` stage 7
runs the same command locally when the stack is present.
"""
