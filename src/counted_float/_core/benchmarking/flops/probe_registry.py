"""The suite registration names every probe that the flops benchmark times, with the inputs that it is timed on."""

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
        probe: The compiled loop that is timed.
        inputs: The generator of the input arrays, which sets the range of the input values.
    """

    benchmark_type: FlopsBenchmarkType
    probe: Callable[..., object]
    inputs: ArrayGenerator


def flops_probe_specs() -> list[ProbeSpec]:
    """Return 1 spec per member of `FlopsBenchmarkType`.

    The order of the specs matters: a seeded run draws the inputs of all probes from 1 random generator, in this
    order.

    Raises:
        RuntimeError: If no C math library is found, which some probes call directly.
    """
    # The probes are imported here and not at module level, because importing them loads numba and binds functions
    # of the C math library. Where that fails, only running the benchmark may fail, not importing this package.
    from . import flops_probes as probes

    return [
        ProbeSpec(FBT.BASELINE, probe=probes.f_baseline, inputs=ArrayGenerator.lin_range(1.0, 2.0)),
        ProbeSpec(FBT.ADD, probe=probes.f_add, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_MINUS, probe=probes.f_add_minus, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_ABS, probe=probes.f_add_abs, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_COPYSIGN, probe=probes.f_add_copysign, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_ADD, probe=probes.f_add_add, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_SUB, probe=probes.f_add_sub, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_ROUND, probe=probes.f_add_round, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.ADD_SQRT, probe=probes.f_add_sqrt, inputs=ArrayGenerator.lin_range(0.0, 1e16)),
        ProbeSpec(FBT.ADD_CBRT, probe=probes.f_add_cbrt, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        # log family (and the chained exp partners, which must share the range so the log
        # cost cancels): measured flat across 2..1000 vs 1e10..1e100, so the range is not
        # load-bearing — kept as registered
        ProbeSpec(FBT.ADD_LOG, probe=probes.f_add_log, inputs=ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG_EXP, probe=probes.f_add_log_exp, inputs=ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG2, probe=probes.f_add_log2, inputs=ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG2_EXP2, probe=probes.f_add_log2_exp2, inputs=ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG10, probe=probes.f_add_log10, inputs=ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG10_EXP10, probe=probes.f_add_log10_exp10, inputs=ArrayGenerator.lin_range(1e10, 1e100)),
        # sin/cos/tan: +/-100 targets the flat general-case plateau (+/-16 .. +/-1e4 measured
        # flat) — +/-2 would underprice (sub-reduction regime), +/-1e6 would overprice
        # (huge-argument reduction regime, ~5-7% above the plateau). The asin/acos chains
        # share sin's range so the sin cost cancels in their subtraction
        ProbeSpec(FBT.ADD_SIN, probe=probes.f_add_sin, inputs=ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_COS, probe=probes.f_add_cos, inputs=ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_TAN, probe=probes.f_add_tan, inputs=ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_SIN_ASIN, probe=probes.f_add_sin_asin, inputs=ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_SIN_ACOS, probe=probes.f_add_sin_acos, inputs=ArrayGenerator.lin_range(-100.0, 100.0)),
        # atan/atan2: +/-100 keeps most magnitudes above 1 (atan's reciprocal branch,
        # the general case) while avoiding the huge-argument regime, where glibc's atan
        # gets ~10% *cheaper* (Apple libm is flat there; atan2 is flat on both) — and it
        # keeps the whole trig family on one range.
        ProbeSpec(FBT.ADD_ATAN, probe=probes.f_add_atan, inputs=ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_ATAN2, probe=probes.f_add_atan2, inputs=ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_HYPOT, probe=probes.f_add_hypot, inputs=ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_HYPOT_SCALED2, probe=probes.f_add_hypot_scaled2, inputs=ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_HYPOT_SCALED8, probe=probes.f_add_hypot_scaled8, inputs=ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_DIST2, probe=probes.f_add_dist2, inputs=ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_DIST8, probe=probes.f_add_dist8, inputs=ArrayGenerator.lin_range(-1e6, 1e6)),
        # sumprod: compensated mul/add/fma arithmetic has no input-dependent regimes, so the
        # range is not load-bearing; +/-1 keeps the fed-back chain bounded (it grows by at
        # most the number of elements per iteration)
        ProbeSpec(FBT.ADD_SUMPROD2, probe=probes.f_add_sumprod2, inputs=ArrayGenerator.lin_range(-1.0, 1.0)),
        ProbeSpec(FBT.ADD_SUMPROD8, probe=probes.f_add_sumprod8, inputs=ArrayGenerator.lin_range(-1.0, 1.0)),
        ProbeSpec(FBT.ADD_LOG1P, probe=probes.f_add_log1p, inputs=ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG1P_EXPM1, probe=probes.f_add_log1p_expm1, inputs=ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_FMOD, probe=probes.f_add_fmod, inputs=ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.ADD_REMAINDER, probe=probes.f_add_remainder, inputs=ArrayGenerator.log_range(1e-16, 1e16)),
        # tanh saturates to +/-1 via a cheap early-return for |arg| > ~20, so (unlike the
        # periodic sin/cos/tan) keep inputs small to measure its real, exp-based cost
        ProbeSpec(FBT.ADD_TANH, probe=probes.f_add_tanh, inputs=ArrayGenerator.lin_range(-5.0, 5.0)),
        # asinh/acosh: moderate arguments price the general case — huge arguments
        # (1e10..1e100) would land in the asymptotic asinh(x) ~ log(2x) shortcut regime,
        # measured ~35-40% cheaper than the flat 0.5..1e6 plateau. The sinh/cosh chains
        # share the range so the asinh/acosh cost cancels in their subtraction (their own
        # arguments are the moderate asinh/acosh outputs). acosh's positive range also
        # keeps its argument >= 1 (acosh's domain)
        ProbeSpec(FBT.ADD_ASINH, probe=probes.f_add_asinh, inputs=ArrayGenerator.lin_range(0.5, 3.0)),
        ProbeSpec(FBT.ADD_ASINH_SINH, probe=probes.f_add_asinh_sinh, inputs=ArrayGenerator.lin_range(0.5, 3.0)),
        ProbeSpec(FBT.ADD_ACOSH, probe=probes.f_add_acosh, inputs=ArrayGenerator.lin_range(2.0, 10.0)),
        ProbeSpec(FBT.ADD_ACOSH_COSH, probe=probes.f_add_acosh_cosh, inputs=ArrayGenerator.lin_range(2.0, 10.0)),
        ProbeSpec(FBT.ADD_HALFSIN, probe=probes.f_add_halfsin, inputs=ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_HALFSIN_ATANH, probe=probes.f_add_halfsin_atanh, inputs=ArrayGenerator.lin_range(-1e6, 1e6)),
        # gamma/lgamma: the sin bound makes these probes insensitive to the input range (it
        # only perturbs the sin argument), so any finite range works — match the halfsin span
        ProbeSpec(FBT.ADD_GAMMABASE, probe=probes.f_add_gammabase, inputs=ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(
            FBT.ADD_GAMMABASE_GAMMA, probe=probes.f_add_gammabase_gamma, inputs=ArrayGenerator.lin_range(-1e6, 1e6)
        ),
        ProbeSpec(
            FBT.ADD_GAMMABASE_LGAMMA, probe=probes.f_add_gammabase_lgamma, inputs=ArrayGenerator.lin_range(-1e6, 1e6)
        ),
        # erf/erfc saturate to constants at the tails via cheap fast-paths (erf: |x|>~6; erfc:
        # x>~27), so — like tanh — keep the argument small to measure their real, polynomial cost
        ProbeSpec(FBT.ADD_ERF, probe=probes.f_add_erf, inputs=ArrayGenerator.lin_range(0.5, 2.0)),
        ProbeSpec(FBT.ADD_ERFC, probe=probes.f_add_erfc, inputs=ArrayGenerator.lin_range(0.5, 2.5)),
        # pow: measured flat (log 0.5..2 vs log 0.1..10) — kept; the geomean-1 log range
        # also keeps the chained tmp ** x bounded
        ProbeSpec(FBT.POW, probe=probes.f_pow, inputs=ArrayGenerator.log_range(0.1, 10.0)),
        ProbeSpec(FBT.POW_POW, probe=probes.f_pow_pow, inputs=ArrayGenerator.log_range(0.1, 10.0)),
        ProbeSpec(FBT.SUB, probe=probes.f_sub, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.SUB_SUB, probe=probes.f_sub_sub, inputs=ArrayGenerator.lin_range(-1e16, 1e16)),
        ProbeSpec(FBT.MUL, probe=probes.f_mul, inputs=ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.MUL_MUL, probe=probes.f_mul_mul, inputs=ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.DIV, probe=probes.f_div, inputs=ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.DIV_DIV, probe=probes.f_div_div, inputs=ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.FMA, probe=probes.f_fma, inputs=ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.FMA_FMA, probe=probes.f_fma_fma, inputs=ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.LTE_ADDSUB, probe=probes.f_lte_addsub, inputs=ArrayGenerator.lin_range(1.0, 1e16)),
    ]
