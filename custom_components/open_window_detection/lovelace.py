"""Lovelace configuration generator for the three-source comparison
graph (FR-4 AC4.1): one chart with the measured window state, the
algorithm probability and the ML probability, plus a native
history-card fallback for instances without apexcharts-card.

Framework-free: standard library only (NFR-1).
"""

from __future__ import annotations

from typing import Optional


def _q(value: str) -> str:
    """YAML double-quoted scalar."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def apexcharts_card(name: str, measured: Optional[str],
                    algorithm: str, algo_probability: str,
                    ml: Optional[str],
                    ml_probability: Optional[str]) -> str:
    """apexcharts-card YAML comparing the three sources (FR-4).

    ``measured`` and ``ml`` may be None (no window sensor configured,
    no trained model yet): the missing series are omitted, which keeps
    the chart valid in every configuration.
    """
    series = []
    if measured:
        series.append(
            "          - entity: " + _q(measured) + "\n"
            "            name: Measured window\n"
            "            type: step\n"
            "            stroke_width: 2\n"
            "            color: \"#44739e\"\n")
    series.append(
        "          - entity: " + _q(algo_probability) + "\n"
        "            name: Algorithm probability\n"
        "            type: line\n"
        "            stroke_width: 2\n"
        "            color: \"#e0b400\"\n"
        "            yaxis_id: p\n")
    if ml_probability:
        series.append(
            "          - entity: " + _q(ml_probability) + "\n"
            "            name: ML probability\n"
            "            type: line\n"
            "            stroke_width: 2\n"
            "            color: \"#e54545\"\n"
            "            yaxis_id: p\n")
    series.append(
        "          - entity: " + _q(algorithm) + "\n"
        "            name: Algorithm window open\n"
        "            type: step\n"
        "            stroke_width: 2\n"
        "            curve: stepline\n"
        "            color: \"#e0b400\"\n")
    if ml:
        series.append(
            "          - entity: " + _q(ml) + "\n"
            "            name: ML window open\n"
            "            type: step\n"
            "            stroke_width: 2\n"
            "            color: \"#e54545\"\n")

    return (
        "type: custom:apexcharts-card\n"
        "header:\n"
        "  title: " + _q(name) + "\n"
        "  show: true\n"
        "graph_span: 24h\n"
        "yaxis:\n"
        "  - id: binary\n"
        "    min: -0.1\n"
        "    max: 1.1\n"
        "    apex_config:\n"
        "      tickAmount: 2\n"
        "  - id: p\n"
        "    min: 0\n"
        "    max: 100\n"
        "    opposite: true\n"
        "    decimals: 0\n"
        "series:\n" + "".join(series))


def history_card(name: str, measured: Optional[str], algorithm: str,
                 ml: Optional[str]) -> str:
    """Native history-card fallback (FR-4 AC4.1): no custom resources.

    Compares the two predicted binary states with the measured state;
    probabilities stay available on their own sensors.
    """
    entities = [_q(measured), _q(algorithm)]
    if ml:
        entities.append(_q(ml))
    return (
        "type: history-graph\n"
        "title: " + _q(name) + "\n"
        "hours_to_show: 24\n"
        "entities:\n"
        "  - " + "\n  - ".join(entities))


def dashboard_yaml(name: str, measured: Optional[str], algorithm: str,
                   algo_probability: str, ml: Optional[str],
                   ml_probability: Optional[str]) -> str:
    """The configuration the lovelace_config service returns
    (FR-4 AC4.2): the apexcharts-card proposal, with the native
    fallback appended as a comment block."""
    main = apexcharts_card(name, measured, algorithm, algo_probability,
                           ml, ml_probability)
    fallback = history_card(name, measured, algorithm, ml)
    commented = "\n".join(
        "# " + line if line else "#" for line in fallback.splitlines())
    return main + "\n\n# Without apexcharts-card:\n" + commented + "\n"
