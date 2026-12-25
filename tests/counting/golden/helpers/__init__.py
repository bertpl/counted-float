"""Machinery the golden tests run on: probe execution, outcome comparison, and the assertions."""

from .coverage import CorpusCoverage, reachable_dunders
from .docs_anchors import interpretation_slugs, rules_anchors
from .runner import REGIMES, assert_result_shape, gate_reason, run_probe

__all__ = [
    "REGIMES",
    "CorpusCoverage",
    "assert_result_shape",
    "gate_reason",
    "interpretation_slugs",
    "reachable_dunders",
    "rules_anchors",
    "run_probe",
]
