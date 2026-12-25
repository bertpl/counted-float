"""This package measures what each type of flop costs on this machine, for which it needs the `benchmarking` extra.

`run_counted_float_benchmark` is a deprecated name of `evaluate_counting_overhead` in
`counted_float.evaluation`. That function is not in this package, because it measures this library and not the
machine.
"""

import warnings

from counted_float._core.benchmarking import FlopsBenchmarkResults, run_flops_benchmark

__all__ = [
    "FlopsBenchmarkResults",
    "run_counted_float_benchmark",
    "run_flops_benchmark",
]


def __getattr__(name: str) -> object:
    """Return `evaluate_counting_overhead` for its deprecated name, and issue a `DeprecationWarning`.

    Python calls this function only for names that this module doesn't have. The warning points to the line
    that uses the name.
    """
    if name == "run_counted_float_benchmark":
        from counted_float.evaluation import evaluate_counting_overhead

        warnings.warn(
            "run_counted_float_benchmark has moved to counted_float.evaluation as "
            "evaluate_counting_overhead; this alias will be removed in the next major version.",
            DeprecationWarning,
            stacklevel=2,
        )
        # The name is added to this module, so that Python doesn't call this function again. Otherwise,
        # `from ... import` would issue the warning twice, because it looks the name up twice.
        globals()[name] = evaluate_counting_overhead
        return evaluate_counting_overhead
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
