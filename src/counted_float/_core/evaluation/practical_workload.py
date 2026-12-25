"""The practical mixed workload: a bisection whose zero function does lgamma work.

The per-flop-type loops state the overhead range's endpoints; this workload shows where a
realistic mix lands inside it. Each bisection iteration combines the machinery's cheap operator
work (add, multiply, subtract, comparisons) with one expensive patched-math call per function
evaluation, so neither regime dominates by construction.

lgamma is the expensive ingredient rather than gamma because it is monotonic for x >= 2 (so the
bracket below always straddles exactly one root) and never overflows on the bracket, where
gamma(x) already overflows for moderate x.
"""

import math

from counted_float._core.counting import CountedFloat, FlopCountingContext
from counted_float._core.micro_benchmarking import MicroBenchmark

# Bracket and target: lgamma(2) = 0 and lgamma(100) ~ 359, so lgamma(x) - target has exactly one
# root inside the bracket, and the bisection runs its full course for any tolerance
_BRACKET_LO = 2.0
_BRACKET_HI = 100.0
_LGAMMA_TARGET = 10.0

# What the report calls this workload, derived from the constants so the label cannot drift
PRACTICAL_WORKLOAD_LABEL = f"bisection of lgamma(x) - {_LGAMMA_TARGET} on [{_BRACKET_LO}, {_BRACKET_HI}]"


def _zero_function(x: float) -> float:
    """The function whose root the bisection hunts: one lgamma call plus one subtract."""
    return math.lgamma(x) - _LGAMMA_TARGET


class BisectionWorkload(MicroBenchmark):
    """This benchmark runs the practical workload on plain floats, or on CountedFloats in a FlopCountingContext.

    The counted variant needs an open FlopCountingContext: math.lgamma is patched only while one is
    open, and only the patched function counts the call and returns a CountedFloat. The workload opens
    this context inside the timed region, where the fixed patch/unpatch cost amortizes over the run's
    target duration.
    """

    def __init__(self, *, in_counting_context: bool) -> None:
        """Create the workload; in_counting_context selects the counted variant."""
        super().__init__(name="CountedFloat" if in_counting_context else "float")
        self._in_counting_context = in_counting_context

    def _run_benchmark(self, n_executions: int) -> None:
        """Run n_executions bisections of _zero_function over the bracket."""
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
        """Run n_executions bisections on numbers of the given type.

        Only the bracket is converted to number_type: with CountedFloat endpoints, every operation
        that follows is counted, provided that the caller has opened a FlopCountingContext.
        """
        for _ in range(n_executions):
            a = number_type(_BRACKET_LO)
            b = number_type(_BRACKET_HI)
            # NOTE: fa/fb are never read (the loop re-evaluates fmid instead); they are kept
            #       on purpose so the probe mimics a realistic bisection workload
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
