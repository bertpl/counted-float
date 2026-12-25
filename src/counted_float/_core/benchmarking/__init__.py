"""This package measures what each type of flop costs on this machine.

The subpackage `flops` holds the benchmark, and needs the `benchmarking` extra. Only `run_flops_benchmark`
imports it, after a check that the extra is installed. Importing this package therefore works without the
extra, and so does reading a stored result.
"""

from counted_float._core.models import FlopsBenchmarkResults

from .runner import run_flops_benchmark

__all__ = ["FlopsBenchmarkResults", "run_flops_benchmark"]
