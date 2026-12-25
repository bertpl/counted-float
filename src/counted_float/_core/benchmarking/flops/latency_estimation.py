"""This module estimates the latency of each flop type from the timings of the benchmark probes.

A probe can't time 1 operation alone, because its loop also executes other operations. The latency of an operation
is therefore the difference between the timings of 2 probes: 1 with the operation, and 1 without it.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from statistics import fmean
from typing import TYPE_CHECKING

from counted_float._core.models import FlopsBenchmarkType, FlopType

if TYPE_CHECKING:
    from collections.abc import Mapping

FBT = FlopsBenchmarkType


@dataclass(frozen=True)
class LatencyFormula:
    """A formula computes the latency of 1 flop type as a difference between probe timings.

    Attributes:
        probe: The probe that executes the flop type on top of the work of the subtracted probes.
        subtracted_probes: The probes whose mean timing is subtracted.
        divisor: The number of times that `probe` executes the flop type on top of the work of the subtracted
            probes.
    """

    probe: FlopsBenchmarkType
    subtracted_probes: tuple[FlopsBenchmarkType, ...]
    divisor: int = 1

    def compute_latency(self, q10s: Mapping[FlopsBenchmarkType, float]) -> float:
        """Return the latency, which is zero or negative when noise exceeds the difference.

        Args:
            q10s: The timing of each probe per array element, as the 10% quantile of its runs.
        """
        return (q10s[self.probe] - fmean(q10s[probe] for probe in self.subtracted_probes)) / self.divisor


# The JSON output of the benchmark lists the latencies in the order of these rows. F2I and I2F have no row, because
# no probe measures them.
LATENCY_FORMULAS: dict[FlopType, LatencyFormula] = {
    FlopType.ABS: LatencyFormula(FBT.ADD_ABS, subtracted_probes=(FBT.ADD,)),
    FlopType.MINUS: LatencyFormula(FBT.ADD_MINUS, subtracted_probes=(FBT.ADD,)),
    FlopType.COPYSIGN: LatencyFormula(FBT.ADD_COPYSIGN, subtracted_probes=(FBT.ADD,)),
    # the COMP probe either adds or subtracts for each element, depending on the comparison, so the
    # mean of the ADD and SUB timings is subtracted
    FlopType.COMP: LatencyFormula(FBT.LTE_ADDSUB, subtracted_probes=(FBT.ADD, FBT.SUB)),
    FlopType.RND: LatencyFormula(FBT.ADD_ROUND, subtracted_probes=(FBT.ADD,)),
    FlopType.ADD: LatencyFormula(FBT.ADD_ADD, subtracted_probes=(FBT.ADD,)),
    FlopType.SUB: LatencyFormula(FBT.ADD_SUB, subtracted_probes=(FBT.ADD,)),
    FlopType.MUL: LatencyFormula(FBT.MUL_MUL, subtracted_probes=(FBT.MUL,)),
    FlopType.DIV: LatencyFormula(FBT.DIV_DIV, subtracted_probes=(FBT.DIV,)),
    FlopType.FMA: LatencyFormula(FBT.FMA_FMA, subtracted_probes=(FBT.FMA,)),
    FlopType.SQRT: LatencyFormula(FBT.ADD_SQRT, subtracted_probes=(FBT.ADD,)),
    FlopType.CBRT: LatencyFormula(FBT.ADD_CBRT, subtracted_probes=(FBT.ADD,)),
    FlopType.EXP: LatencyFormula(FBT.ADD_LOG_EXP, subtracted_probes=(FBT.ADD_LOG,)),
    FlopType.EXP2: LatencyFormula(FBT.ADD_LOG2_EXP2, subtracted_probes=(FBT.ADD_LOG2,)),
    FlopType.EXP10: LatencyFormula(FBT.ADD_LOG10_EXP10, subtracted_probes=(FBT.ADD_LOG10,)),
    FlopType.LOG: LatencyFormula(FBT.ADD_LOG, subtracted_probes=(FBT.ADD,)),
    FlopType.LOG2: LatencyFormula(FBT.ADD_LOG2, subtracted_probes=(FBT.ADD,)),
    FlopType.LOG10: LatencyFormula(FBT.ADD_LOG10, subtracted_probes=(FBT.ADD,)),
    FlopType.POW: LatencyFormula(FBT.POW_POW, subtracted_probes=(FBT.POW,)),
    FlopType.SIN: LatencyFormula(FBT.ADD_SIN, subtracted_probes=(FBT.ADD,)),
    FlopType.COS: LatencyFormula(FBT.ADD_COS, subtracted_probes=(FBT.ADD,)),
    FlopType.TAN: LatencyFormula(FBT.ADD_TAN, subtracted_probes=(FBT.ADD,)),
    FlopType.ASIN: LatencyFormula(FBT.ADD_SIN_ASIN, subtracted_probes=(FBT.ADD_SIN,)),
    FlopType.ACOS: LatencyFormula(FBT.ADD_SIN_ACOS, subtracted_probes=(FBT.ADD_SIN,)),
    FlopType.ATAN: LatencyFormula(FBT.ADD_ATAN, subtracted_probes=(FBT.ADD,)),
    FlopType.ATAN2: LatencyFormula(FBT.ADD_ATAN2, subtracted_probes=(FBT.ADD,)),
    FlopType.HYPOT: LatencyFormula(FBT.ADD_HYPOT, subtracted_probes=(FBT.ADD,)),
    # HYPOT_XARG is the cost of each coordinate after the second. Its 2 probes compute a hypot that scales the
    # coordinates to avoid overflow, with 8 and with 2 coordinates, so their difference is the cost of 6
    # coordinates.
    #
    # With 2 coordinates, this hypot takes about as long as the `hypot` of the C library, which HYPOT
    # measures. The cost of a hypot with more coordinates is therefore HYPOT, plus HYPOT_XARG for each
    # coordinate after the second.
    FlopType.HYPOT_XARG: LatencyFormula(FBT.ADD_HYPOT_SCALED8, subtracted_probes=(FBT.ADD_HYPOT_SCALED2,), divisor=6),
    # DIST has a probe of its own, because dist also subtracts the coordinates of the 2 points
    FlopType.DIST: LatencyFormula(FBT.ADD_DIST2, subtracted_probes=(FBT.ADD,)),
    FlopType.DIST_XARG: LatencyFormula(FBT.ADD_DIST8, subtracted_probes=(FBT.ADD_DIST2,), divisor=6),
    # SUMPROD is the cost of 2 elements, including the last step that turns the extended-precision sum into a
    # float. SUMPROD_XELEM is the cost of each further element, and its 2 probes differ by 6 elements.
    FlopType.SUMPROD: LatencyFormula(FBT.ADD_SUMPROD2, subtracted_probes=(FBT.ADD,)),
    FlopType.SUMPROD_XELEM: LatencyFormula(FBT.ADD_SUMPROD8, subtracted_probes=(FBT.ADD_SUMPROD2,), divisor=6),
    FlopType.LOG1P: LatencyFormula(FBT.ADD_LOG1P, subtracted_probes=(FBT.ADD,)),
    FlopType.EXPM1: LatencyFormula(FBT.ADD_LOG1P_EXPM1, subtracted_probes=(FBT.ADD_LOG1P,)),
    FlopType.FMOD: LatencyFormula(FBT.ADD_FMOD, subtracted_probes=(FBT.ADD,)),
    FlopType.REMAINDER: LatencyFormula(FBT.ADD_REMAINDER, subtracted_probes=(FBT.ADD,)),
    FlopType.TANH: LatencyFormula(FBT.ADD_TANH, subtracted_probes=(FBT.ADD,)),
    FlopType.ASINH: LatencyFormula(FBT.ADD_ASINH, subtracted_probes=(FBT.ADD,)),
    FlopType.SINH: LatencyFormula(FBT.ADD_ASINH_SINH, subtracted_probes=(FBT.ADD_ASINH,)),
    FlopType.ACOSH: LatencyFormula(FBT.ADD_ACOSH, subtracted_probes=(FBT.ADD,)),
    FlopType.COSH: LatencyFormula(FBT.ADD_ACOSH_COSH, subtracted_probes=(FBT.ADD_ACOSH,)),
    FlopType.ATANH: LatencyFormula(FBT.ADD_HALFSIN_ATANH, subtracted_probes=(FBT.ADD_HALFSIN,)),
    # The gamma and lgamma probes first compute 1.5 + 0.5*sin(x), which keeps the argument between 1 and 2.
    # ADD_GAMMABASE computes only that argument, so the difference is the cost of the function.
    FlopType.GAMMA: LatencyFormula(FBT.ADD_GAMMABASE_GAMMA, subtracted_probes=(FBT.ADD_GAMMABASE,)),
    FlopType.LGAMMA: LatencyFormula(FBT.ADD_GAMMABASE_LGAMMA, subtracted_probes=(FBT.ADD_GAMMABASE,)),
    FlopType.ERF: LatencyFormula(FBT.ADD_ERF, subtracted_probes=(FBT.ADD,)),
    FlopType.ERFC: LatencyFormula(FBT.ADD_ERFC, subtracted_probes=(FBT.ADD,)),
}

# Noise can make the difference between 2 timings zero or negative for a cheap flop type, such as ABS, MINUS or COMP.
# No estimated latency is therefore lower than this fraction of the ADD latency. The fraction lies well below the
# latency of the cheapest flop types, so it only replaces estimates that noise has made too low.
MIN_LATENCY_ADD_FRACTION = 0.1


def estimate_flop_latencies(q10s: Mapping[FlopsBenchmarkType, float]) -> dict[FlopType, float]:
    """Return the estimated latency of each flop type that has a formula, in the unit of the timings.

    A latency below `MIN_LATENCY_ADD_FRACTION` times the ADD latency is raised to that minimum.

    Args:
        q10s: The timing of each probe per array element, as the 10% quantile of its runs.
    """
    latencies = {flop_type: formula.compute_latency(q10s) for flop_type, formula in LATENCY_FORMULAS.items()}
    return floor_latencies(latencies)


def floor_latencies(latencies: Mapping[FlopType, float]) -> dict[FlopType, float]:
    """Raise every latency below `MIN_LATENCY_ADD_FRACTION` times the ADD latency to that minimum.

    All returned latencies are positive, so that flop weights can be computed from them: a geometric mean with a
    negative weight would be a complex number. When the ADD latency itself is not positive, the minimum is a tiny
    positive number.
    """
    min_latency = MIN_LATENCY_ADD_FRACTION * max(latencies[FlopType.ADD], sys.float_info.min)
    return {flop_type: max(latency, min_latency) for flop_type, latency in latencies.items()}
