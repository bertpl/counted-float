"""This package measures how much slower code runs on this machine when its flops are counted."""

from counted_float._core.evaluation import (
    CountingOverheadResults,
    ExcludedFlopType,
    PerFlopTypeOverhead,
    evaluate_counting_overhead,
)

__all__ = [
    "CountingOverheadResults",
    "ExcludedFlopType",
    "PerFlopTypeOverhead",
    "evaluate_counting_overhead",
]
