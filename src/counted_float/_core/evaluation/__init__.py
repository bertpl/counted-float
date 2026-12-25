"""This package measures how much slower code runs when its flops are counted."""

from .practical_workload import BisectionWorkload
from .results import CountingOverheadResults, ExcludedFlopType, PerFlopTypeOverhead
from .runner import evaluate_counting_overhead
