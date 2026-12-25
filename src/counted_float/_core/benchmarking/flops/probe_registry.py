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
        # Each exp probe computes a log first, and has the range of the log probe, so that the cost of the log
        # cancels. The choice of the range is not critical: the log probes took equally long for inputs of 2
        # to 1000 and of 1e10 to 1e100.
        ProbeSpec(FBT.ADD_LOG, probes.f_add_log, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG_EXP, probes.f_add_log_exp, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG2, probes.f_add_log2, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG2_EXP2, probes.f_add_log2_exp2, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG10, probes.f_add_log10, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG10_EXP10, probes.f_add_log10_exp10, ArrayGenerator.lin_range(1e10, 1e100)),
        # sin/cos/tan: these inputs measure the general case, because the probes took equally long for ranges
        # from +/-16 to +/-1e4. Other ranges would give a wrong latency:
        # - With +/-2, it would be too low, because small arguments don't have to be reduced to a base
        #   interval first.
        # - With +/-1e6, it would be too high, because that reduction is slower for huge arguments.
        #
        # The asin and acos probes compute a sin first, and have its range, so that the cost of the sin
        # cancels.
        ProbeSpec(FBT.ADD_SIN, probes.f_add_sin, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_COS, probes.f_add_cos, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_TAN, probes.f_add_tan, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_SIN_ASIN, probes.f_add_sin_asin, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_SIN_ACOS, probes.f_add_sin_acos, ArrayGenerator.lin_range(-100.0, 100.0)),
        # atan/atan2: with these inputs, most arguments are larger than 1 in magnitude. That is the general
        # case for atan, which then works with the reciprocal. Huge arguments are avoided, because the atan of
        # glibc is faster for them.
        ProbeSpec(FBT.ADD_ATAN, probes.f_add_atan, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_ATAN2, probes.f_add_atan2, ArrayGenerator.lin_range(-100.0, 100.0)),
        ProbeSpec(FBT.ADD_HYPOT, probes.f_add_hypot, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_HYPOT_SCALED2, probes.f_add_hypot_scaled2, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_HYPOT_SCALED8, probes.f_add_hypot_scaled8, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_DIST2, probes.f_add_dist2, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_DIST8, probes.f_add_dist8, ArrayGenerator.lin_range(-1e6, 1e6)),
        # sumprod: its algorithm takes the same steps for all values, so any range would do. With +/-1, the
        # result that each iteration passes to the next one can't overflow, because it grows by at most the
        # number of elements per iteration.
        ProbeSpec(FBT.ADD_SUMPROD2, probes.f_add_sumprod2, ArrayGenerator.lin_range(-1.0, 1.0)),
        ProbeSpec(FBT.ADD_SUMPROD8, probes.f_add_sumprod8, ArrayGenerator.lin_range(-1.0, 1.0)),
        ProbeSpec(FBT.ADD_LOG1P, probes.f_add_log1p, ArrayGenerator.lin_range(1e10, 1e100)),
        ProbeSpec(FBT.ADD_LOG1P_EXPM1, probes.f_add_log1p_expm1, ArrayGenerator.lin_range(1e10, 1e100)),
        # fmod/remainder: each input value is also the divisor, so the range excludes 0
        ProbeSpec(FBT.ADD_FMOD, probes.f_add_fmod, ArrayGenerator.log_range(1e-16, 1e16)),
        ProbeSpec(FBT.ADD_REMAINDER, probes.f_add_remainder, ArrayGenerator.log_range(1e-16, 1e16)),
        # tanh: for arguments beyond about +/-20, the function returns 1 or -1 without computing it, so the
        # inputs are small
        ProbeSpec(FBT.ADD_TANH, probes.f_add_tanh, ArrayGenerator.lin_range(-5.0, 5.0)),
        # asinh/acosh: these inputs measure the general case, because the probes took equally long for inputs
        # of 0.5 to 1e6. For huge arguments, such as 1e10 to 1e100, the functions use the faster formula
        # log(2x). acosh needs an argument of at least 1, so its range starts higher.
        #
        # The sinh and cosh probes compute an asinh or acosh first, and have its range, so that its cost
        # cancels.
        ProbeSpec(FBT.ADD_ASINH, probes.f_add_asinh, ArrayGenerator.lin_range(0.5, 3.0)),
        ProbeSpec(FBT.ADD_ASINH_SINH, probes.f_add_asinh_sinh, ArrayGenerator.lin_range(0.5, 3.0)),
        ProbeSpec(FBT.ADD_ACOSH, probes.f_add_acosh, ArrayGenerator.lin_range(2.0, 10.0)),
        ProbeSpec(FBT.ADD_ACOSH_COSH, probes.f_add_acosh_cosh, ArrayGenerator.lin_range(2.0, 10.0)),
        ProbeSpec(FBT.ADD_HALFSIN, probes.f_add_halfsin, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_HALFSIN_ATANH, probes.f_add_halfsin_atanh, ArrayGenerator.lin_range(-1e6, 1e6)),
        # gamma/lgamma: the input is only used in the argument of a sin, which keeps the argument of gamma and
        # lgamma between 1 and 2. Any finite range would do; this is the range of ADD_HALFSIN.
        ProbeSpec(FBT.ADD_GAMMABASE, probes.f_add_gammabase, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_GAMMABASE_GAMMA, probes.f_add_gammabase_gamma, ArrayGenerator.lin_range(-1e6, 1e6)),
        ProbeSpec(FBT.ADD_GAMMABASE_LGAMMA, probes.f_add_gammabase_lgamma, ArrayGenerator.lin_range(-1e6, 1e6)),
        # erf/erfc: for large arguments, beyond about 6 for erf and 27 for erfc, the functions return a
        # constant without computing it. erf is also faster below about 0.5. The inputs therefore lie between
        # these limits.
        ProbeSpec(FBT.ADD_ERF, probes.f_add_erf, ArrayGenerator.lin_range(0.5, 2.0)),
        ProbeSpec(FBT.ADD_ERFC, probes.f_add_erfc, ArrayGenerator.lin_range(0.5, 2.5)),
        # pow: each iteration raises the result of the previous one to the power of an input. The result stays
        # bounded, because the product of the inputs so far stays between 0.1 and 10.
        #
        # The width of the range is not critical: the probes took equally long for inputs of 0.5 to 2 and of
        # 0.1 to 10.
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
