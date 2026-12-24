"""The suite registration, or probe registry, names every probe of the flops benchmark and its inputs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from counted_float._core.models import FlopsBenchmarkType

from .array_generator import ArrayGenerator

if TYPE_CHECKING:
    from collections.abc import Callable

FBT = FlopsBenchmarkType


@dataclass(frozen=True)
class ProbeSpec:
    """A spec registers 1 probe of the flops benchmark.

    Attributes:
        benchmark_type: The key of the probe in the benchmark results.
        probe_function: The compiled loop that is timed.
        input_generator: The generator of the input arrays, which sets the range of the input values.
    """

    benchmark_type: FlopsBenchmarkType
    probe_function: Callable[..., object]
    input_generator: ArrayGenerator


def flops_probe_specs() -> list[ProbeSpec]:
    """Return the suite registration: 1 spec per member of `FlopsBenchmarkType`.

    The order of the specs matters: a seeded run draws the inputs of all probes from 1 random generator, in this
    order.

    Raises:
        RuntimeError: If the C math library, which some probes call directly, is not found.
    """
    # The probes are imported here and not at module level, because importing them loads numba and binds functions
    # of the C math library. If that import fails, running the benchmark fails, but importing this package still works.
    from . import flops_probes as probes

    return [
        ProbeSpec(FBT.BASELINE, probes.f_baseline, ArrayGenerator.lin_range(1.0, 2.0)),
        ProbeSpec(FBT.ADD, probes.f_add, ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_MINUS, probes.f_add_minus, ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_ABS, probes.f_add_abs, ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_COPYSIGN, probes.f_add_copysign, ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_ADD, probes.f_add_add, ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_SUB, probes.f_add_sub, ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_ROUND, probes.f_add_round, ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_SQRT, probes.f_add_sqrt, ArrayGenerator.lin_range(0.0, 1e16)),
        ProbeSpec(FBT.ADD_CBRT, probes.f_add_cbrt, ArrayGenerator.lin_range(-1e16, 1e16)),
        # log family (and the chained exp partners, which must share the range so the log
        # cost cancels): measured flat across 2..1000 vs 1e10..1e100, so the range is not
        # load-bearing — kept as registered
        ProbeSpec(FBT.ADD_LOG, probes.f_add_log, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG_EXP, probes.f_add_log_exp, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG2, probes.f_add_log2, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG2_EXP2, probes.f_add_log2_exp2, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG10, probes.f_add_log10, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG10_EXP10, probes.f_add_log10_exp10, ArrayGenerator.lin_range(1e10, 1e100)),
        # sin/cos/tan: +/-100 targets the flat general-case plateau (+/-16 .. +/-1e4 measured
        # flat) — +/-2 would underprice (sub-reduction regime), +/-1e6 would overprice
        # (huge-argument reduction regime, ~5-7% above the plateau). The asin/acos chains
        # share sin's range so the sin cost cancels in their subtraction
        ProbeSpec(FBT.ADD_SIN, probes.f_add_sin, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_COS, probes.f_add_cos, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_TAN, probes.f_add_tan, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_SIN_ASIN, probes.f_add_sin_asin, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_SIN_ACOS, probes.f_add_sin_acos, ArrayGenerator.lin_range(-100.0, 100.0)),
        # atan/atan2: +/-100 keeps most magnitudes above 1 (atan's reciprocal branch,
        # the general case) while avoiding the huge-argument regime, where glibc's atan
        # gets ~10% *cheaper* (Apple libm is flat there; atan2 is flat on both) — and it
        # keeps the whole trig family on one range.
        ProbeSpec(FBT.ADD_ATAN, probes.f_add_atan, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_ATAN2, probes.f_add_atan2, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_HYPOT, probes.f_add_hypot, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_HYPOT_SCALED2, probes.f_add_hypot_scaled2, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_HYPOT_SCALED8, probes.f_add_hypot_scaled8, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_DIST2, probes.f_add_dist2, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_DIST8, probes.f_add_dist8, ArrayGenerator.lin_range(-1e6, 1e6)),
        # sumprod: compensated mul/add/fma arithmetic has no input-dependent regimes, so the
        # range is not load-bearing; +/-1 keeps the fed-back chain bounded (it grows by at
        # most the number of elements per iteration)
        ProbeSpec(FBT.ADD_SUMPROD2, probes.f_add_sumprod2, ArrayGenerator.lin_range(-1.0, 1.0)),
        ProbeSpec(FBT.ADD_SUMPROD8, probes.f_add_sumprod8, ArrayGenerator.lin_range(-1.0, 1.0)),
        ProbeSpec(FBT.ADD_LOG1P, probes.f_add_log1p, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG1P_EXPM1, probes.f_add_log1p_expm1, ArrayGenerator.lin_range(1e10, 1e100)),
        # fmod/remainder: each input value is also the divisor, so the range excludes zero
        ProbeSpec(FBT.ADD_FMOD, probes.f_add_fmod, ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.ADD_REMAINDER, probes.f_add_remainder, ArrayGenerator.log_range(1e-16, 1e16)),
        # tanh saturates to +/-1 via a cheap early-return for |arg| > ~20, so (unlike the
        # periodic sin/cos/tan) keep inputs small to measure its real, exp-based cost
        ProbeSpec(FBT.ADD_TANH, probes.f_add_tanh, ArrayGenerator.lin_range(-5.0, 5.0)),
        # asinh/acosh: moderate arguments price the general case — huge arguments
        # (1e10..1e100) would land in the asymptotic asinh(x) ~ log(2x) shortcut regime,
        # measured ~35-40% cheaper than the flat 0.5..1e6 plateau. The sinh/cosh chains
        # share the range so the asinh/acosh cost cancels in their subtraction (their own
        # arguments are the moderate asinh/acosh outputs). acosh's positive range also
        # keeps its argument >= 1 (acosh's domain)
        ProbeSpec(FBT.ADD_ASINH, probes.f_add_asinh, ArrayGenerator.lin_range(0.5, 3.0)),
        ProbeSpec(FBT.ADD_ASINH_SINH, probes.f_add_asinh_sinh, ArrayGenerator.lin_range(0.5, 3.0)),
        ProbeSpec(FBT.ADD_ACOSH, probes.f_add_acosh, ArrayGenerator.lin_range(2.0, 10.0)),
        ProbeSpec(FBT.ADD_ACOSH_COSH, probes.f_add_acosh_cosh, ArrayGenerator.lin_range(2.0, 10.0)),
        ProbeSpec(FBT.ADD_HALFSIN, probes.f_add_halfsin, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_HALFSIN_ATANH, probes.f_add_halfsin_atanh, ArrayGenerator.lin_range(-1e6, 1e6)),
        # gamma/lgamma: the sin bound makes these probes insensitive to the input range (it
        # only perturbs the sin argument), so any finite range works — match the halfsin span
        ProbeSpec(FBT.ADD_GAMMABASE, probes.f_add_gammabase, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_GAMMABASE_GAMMA, probes.f_add_gammabase_gamma, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_GAMMABASE_LGAMMA, probes.f_add_gammabase_lgamma, ArrayGenerator.lin_range(-1e6, 1e6)),
        # erf/erfc saturate to constants at the tails via cheap fast-paths (erf: |x|>~6; erfc:
        # x>~27), so — like tanh — keep the argument small to measure their real, polynomial cost
        ProbeSpec(FBT.ADD_ERF, probes.f_add_erf, ArrayGenerator.lin_range(0.5, 2.0)),
        ProbeSpec(FBT.ADD_ERFC, probes.f_add_erfc, ArrayGenerator.lin_range(0.5, 2.5)),
        # pow: measured flat (log 0.5..2 vs log 0.1..10) — kept; the geomean-1 log range
        # also keeps the chained tmp ** x bounded
        ProbeSpec(FBT.POW, probes.f_pow, ArrayGenerator.log_range(0.1, 10.0)),
        ProbeSpec(FBT.POW_POW, probes.f_pow_pow, ArrayGenerator.log_range(0.1, 10.0)),
        ProbeSpec(FBT.SUB, probes.f_sub, ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.SUB_SUB, probes.f_sub_sub, ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.MUL, probes.f_mul, ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.MUL_MUL, probes.f_mul_mul, ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.DIV, probes.f_div, ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.DIV_DIV, probes.f_div_div, ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.FMA, probes.f_fma, ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.FMA_FMA, probes.f_fma_fma, ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.LTE_ADDSUB, probes.f_lte_addsub, ArrayGenerator.lin_range(1.0, 1e16)),
    ]
