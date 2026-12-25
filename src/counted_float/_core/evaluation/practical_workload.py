"""This module defines the practical workload: a bisection that finds the root of `lgamma(x)` minus a constant.

The overhead of counting differs per flop type. A bisection shows it for code with a mix of them: each
iteration computes a midpoint, compares, and calls `math.lgamma` once.

`lgamma` increases for x >= 2, so there is exactly 1 root between the limits below. `gamma` increases too, but
overflows for x above about 171.
"""

import math

from counted_float._core.counting import CountedFloat, FlopCountingContext
from counted_float._core.micro_benchmarking import MicroBenchmark

# lgamma(2) is 0 and lgamma(100) is about 359, so the root lies between these limits.
_BRACKET_LO = 2.0
_BRACKET_HI = 100.0
_LGAMMA_TARGET = 10.0

# The printed report uses this text to describe the workload.
PRACTICAL_WORKLOAD_LABEL = f"bisection of lgamma(x) - {_LGAMMA_TARGET} on [{_BRACKET_LO}, {_BRACKET_HI}]"


def _zero_function(x: float) -> float:
    """Return the function of which the bisection finds the root."""
    return math.lgamma(x) - _LGAMMA_TARGET


class BisectionWorkload(MicroBenchmark):
    """This benchmark runs the bisection on plain floats, or on `CountedFloat` values in a `FlopCountingContext`.

    The context is opened inside the timed code, because `math.lgamma` only counts while a context is open.
    Opening it takes little time compared with a run.
    """

    def __init__(self, *, in_counting_context: bool) -> None:
        """Create the workload.

        Args:
            in_counting_context: Whether to run on `CountedFloat` values in a context, and not on plain
                floats.
        """
        super().__init__(name="CountedFloat" if in_counting_context else "float")
        self._in_counting_context = in_counting_context

    def _run_benchmark(self, n_executions: int) -> None:
        """Run the bisection `n_executions` times."""
        if self._in_counting_context:
            with FlopCountingContext():
                self._run_bisections(CountedFloat, n_executions)
        else:
            self._run_bisections(float, n_executions)

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    @staticmethod
    def _run_bisections(number_type: type[float], n_executions: int) -> None:
        """Run the bisection `n_executions` times on numbers of the given type.

        Only the 2 limits are converted to `number_type`. With `CountedFloat`, all operations that follow are
        counted, provided that the caller has opened a `FlopCountingContext`.
        """
        for _ in range(n_executions):
            a = number_type(_BRACKET_LO)
            b = number_type(_BRACKET_HI)
            # fa and fb are not used. They are computed, because a typical bisection does that too.
            fa = _zero_function(a)
            fb = _zero_function(b)
            while b - a > 1e-12:
                mid = 0.5 * (a + b)
                fmid = _zero_function(mid)
                if fmid < 0:
                    a = mid
                    fa = fmid  # noqa: F841
                else:
                    b = mid
                    fb = fmid  # noqa: F841
