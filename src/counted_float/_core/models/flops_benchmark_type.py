"""This module defines the names of the benchmark probes."""

from enum import StrEnum


class FlopsBenchmarkType(StrEnum):
    """Each member names 1 probe of the flops benchmark, which is a loop with 1 combination of operations.

    The name lists the operations. The latency of a flop type is the difference between the timings of probes,
    such as ADD_SQRT minus ADD for SQRT (see `latency_estimation`).
    """

    BASELINE = "baseline"
    ADD = "add"
    ADD_MINUS = "add_minus"
    ADD_ABS = "add_abs"
    ADD_COPYSIGN = "add_copysign"
    ADD_ADD = "add_add"
    ADD_SUB = "add_sub"
    ADD_ROUND = "add_round"
    ADD_SQRT = "add_sqrt"
    ADD_CBRT = "add_cbrt"
    ADD_LOG = "add_log"
    ADD_LOG_EXP = "add_log_exp"
    ADD_LOG2 = "add_log2"
    ADD_LOG2_EXP2 = "add_log2_exp2"
    ADD_LOG10 = "add_log10"
    ADD_LOG10_EXP10 = "add_log10_exp10"
    ADD_SIN = "add_sin"
    ADD_COS = "add_cos"
    ADD_TAN = "add_tan"
    ADD_SIN_ASIN = "add_sin_asin"
    ADD_SIN_ACOS = "add_sin_acos"
    ADD_ATAN = "add_atan"
    ADD_ATAN2 = "add_atan2"
    ADD_HYPOT = "add_hypot"
    # These 2 probes compute a `hypot` of 2 and of 8 coordinates that scales them to avoid overflow.
    # HYPOT_XARG follows from their difference, and HYPOT from ADD_HYPOT, which calls the C library.
    ADD_HYPOT_SCALED2 = "add_hypot_scaled2"
    ADD_HYPOT_SCALED8 = "add_hypot_scaled8"
    # These 2 probes compute a distance in 2 and in 8 dimensions, with the same scaling. DIST follows from the
    # first one, and DIST_XARG from their difference.
    ADD_DIST2 = "add_dist2"
    ADD_DIST8 = "add_dist8"
    # These 2 probes run CPython's extended-precision algorithm for `math.sumprod` on 2 and on 8 elements.
    # SUMPROD follows from the first one, and SUMPROD_XELEM from their difference.
    ADD_SUMPROD2 = "add_sumprod2"
    ADD_SUMPROD8 = "add_sumprod8"
    ADD_LOG1P = "add_log1p"
    ADD_LOG1P_EXPM1 = "add_log1p_expm1"
    ADD_FMOD = "add_fmod"
    ADD_REMAINDER = "add_remainder"
    ADD_TANH = "add_tanh"
    ADD_ASINH = "add_asinh"
    ADD_ASINH_SINH = "add_asinh_sinh"
    ADD_ACOSH = "add_acosh"
    ADD_ACOSH_COSH = "add_acosh_cosh"
    ADD_HALFSIN = "add_halfsin"
    ADD_HALFSIN_ATANH = "add_halfsin_atanh"
    # This probe computes 1.5 + 0.5*sin(x), a value between 1 and 2. The next 2 probes pass that value to
    # gamma or lgamma, so that the results can't grow until they overflow.
    ADD_GAMMABASE = "add_gammabase"
    ADD_GAMMABASE_GAMMA = "add_gammabase_gamma"
    ADD_GAMMABASE_LGAMMA = "add_gammabase_lgamma"
    ADD_ERF = "add_erf"
    ADD_ERFC = "add_erfc"
    POW = "pow"
    POW_POW = "pow_pow"
    SUB = "sub"
    SUB_SUB = "sub_sub"
    MUL = "mul"
    MUL_MUL = "mul_mul"
    DIV = "div"
    DIV_DIV = "div_div"
    FMA = "fma"
    FMA_FMA = "fma_fma"
    LTE_ADDSUB = "lte_addsub"
