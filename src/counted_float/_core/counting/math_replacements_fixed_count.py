"""Each function in this module replaces a `math` function that always counts the same flops.

A replacement whose arguments include no `CountedFloat` only returns the result of the original function.
Otherwise it does 3 things:

1. It calls the original function. This comes before the counting, because a call that raises counts nothing.
2. It adds the flops to the counts of the calling thread. Each function writes out the `try`/`except` that
   finds these counts, because a shared helper would slow down every counted call; see `thread_counter`.
3. It returns the result, as a `CountedFloat` when the result is a float.

Each function tests `type(x) is CountedFloat`, because `isinstance` is slower for a plain float.
`CountedFloat` can't be subclassed, so the 2 tests differ only for an object that fakes its `__class__`. Such
an object isn't counted.

The docstrings of the functions explain the counts where these are not obvious. They use 2 terms:

- The compiled port is the imaginary C translation of the Python code that the cost model prices. For the
  compiled port, an argument that is not a `CountedFloat` is a constant.
- A citation such as "rule 3 - formula-price-is-fixed" names a rule of docs/cost_model_rules.md and an entry of
  docs/cost_model_interpretations.md.

`FIXED_COUNT_REPLACEMENTS` lists the replacements, and `math_patching` puts them into `math`.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from . import math_originals
from .counted_float import CountedFloat
from .thread_counter import _TLS, _create_thread_state

if TYPE_CHECKING:
    from collections.abc import Callable

    from .thread_counter import CountsTarget


# ==================================================================================================
#  Replacements
# ==================================================================================================
def math_sqrt(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.sqrt(x)  # x < 0 raises an error
        try:
            _TLS.flop_counts.SQRT += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().SQRT += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.sqrt(x)


def math_cbrt(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.cbrt(x)
        try:
            _TLS.flop_counts.CBRT += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().CBRT += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.cbrt(x)


def math_log2(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.log2(x)  # x <= 0 raises an error
        try:
            _TLS.flop_counts.LOG2 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().LOG2 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.log2(x)


def math_log10(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.log10(x)  # x <= 0 raises an error
        try:
            _TLS.flop_counts.LOG10 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().LOG10 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.log10(x)


def math_exp(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.exp(x)  # an overflow raises an error
        try:
            _TLS.flop_counts.EXP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().EXP += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.exp(x)


def math_exp2(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.exp2(x)  # an overflow raises an error
        try:
            _TLS.flop_counts.EXP2 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().EXP2 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.exp2(x)


def math_sin(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.sin(x)  # an infinite x raises an error
        try:
            _TLS.flop_counts.SIN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().SIN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.sin(x)


def math_cos(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.cos(x)  # an infinite x raises an error
        try:
            _TLS.flop_counts.COS += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COS += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.cos(x)


def math_tan(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.tan(x)  # an infinite x raises an error
        try:
            _TLS.flop_counts.TAN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().TAN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.tan(x)


def math_asin(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.asin(x)  # |x| > 1 raises an error
        try:
            _TLS.flop_counts.ASIN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ASIN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.asin(x)


def math_acos(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.acos(x)  # |x| > 1 raises an error
        try:
            _TLS.flop_counts.ACOS += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ACOS += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.acos(x)


def math_atan(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.atan(x)
        try:
            _TLS.flop_counts.ATAN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ATAN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.atan(x)


def math_atan2(y: float, x: float, /) -> float | CountedFloat:
    if type(y) is CountedFloat or type(x) is CountedFloat:
        result = math_originals.atan2(y, x)
        try:
            _TLS.flop_counts.ATAN2 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ATAN2 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.atan2(y, x)


def math_expm1(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.expm1(x)  # an overflow raises an error
        try:
            _TLS.flop_counts.EXPM1 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().EXPM1 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.expm1(x)


def math_log1p(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.log1p(x)  # x <= -1 raises an error
        try:
            _TLS.flop_counts.LOG1P += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().LOG1P += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.log1p(x)


def math_fmod(x: float, y: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat or type(y) is CountedFloat:
        result = math_originals.fmod(x, y)  # y == 0 or an infinite x raises an error
        try:
            _TLS.flop_counts.FMOD += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().FMOD += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.fmod(x, y)


def math_remainder(x: float, y: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat or type(y) is CountedFloat:
        result = math_originals.remainder(x, y)  # y == 0 or an infinite x raises an error
        try:
            _TLS.flop_counts.REMAINDER += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().REMAINDER += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.remainder(x, y)


def math_fabs(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.fabs(x)
        try:
            _TLS.flop_counts.ABS += 1  # the compiled port uses the same instruction as for abs(x)
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ABS += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.fabs(x)


def math_sinh(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.sinh(x)  # an overflow raises an error
        try:
            _TLS.flop_counts.SINH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().SINH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.sinh(x)


def math_cosh(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.cosh(x)  # an overflow raises an error
        try:
            _TLS.flop_counts.COSH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COSH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.cosh(x)


def math_tanh(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.tanh(x)
        try:
            _TLS.flop_counts.TANH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().TANH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.tanh(x)


def math_asinh(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.asinh(x)
        try:
            _TLS.flop_counts.ASINH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ASINH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.asinh(x)


def math_acosh(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.acosh(x)  # x < 1 raises an error
        try:
            _TLS.flop_counts.ACOSH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ACOSH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.acosh(x)


def math_atanh(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.atanh(x)  # |x| >= 1 raises an error
        try:
            _TLS.flop_counts.ATANH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ATANH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.atanh(x)


def math_gamma(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.gamma(x)  # 0, -1, -2, ... and an overflow raise an error
        try:
            _TLS.flop_counts.GAMMA += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().GAMMA += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.gamma(x)


def math_lgamma(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.lgamma(x)  # 0, -1, -2, ... and an overflow raise an error
        try:
            _TLS.flop_counts.LGAMMA += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().LGAMMA += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.lgamma(x)


def math_erf(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.erf(x)
        try:
            _TLS.flop_counts.ERF += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ERF += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.erf(x)


def math_erfc(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.erfc(x)
        try:
            _TLS.flop_counts.ERFC += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ERFC += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.erfc(x)


def math_degrees(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.degrees(x)
        try:
            _TLS.flop_counts.MUL += 1  # the compiled port computes x * (180/pi), where 180/pi is a constant
        except AttributeError:  # first counted op on this thread
            _create_thread_state().MUL += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.degrees(x)


def math_radians(x: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.radians(x)
        try:
            _TLS.flop_counts.MUL += 1  # the compiled port computes x * (pi/180), where pi/180 is a constant
        except AttributeError:  # first counted op on this thread
            _create_thread_state().MUL += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.radians(x)


def math_copysign(x: float, y: float, /) -> float | CountedFloat:
    if type(x) is CountedFloat or type(y) is CountedFloat:
        result = math_originals.copysign(x, y)
        try:
            _TLS.flop_counts.COPYSIGN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COPYSIGN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.copysign(x, y)


def math_fma(x: float, y: float, z: float, /) -> float | CountedFloat:
    """Return `math.fma(x, y, z)`, counted as FMA.

    No constant makes the call cheaper, because the author of the code asked for 1 fused operation
    (rule 1 - fma-stays-as-written). This function is the only way to count FMA: `x*y + z` always counts MUL +
    ADD, even though a compiler may fuse the 2 operations.
    """
    if type(x) is CountedFloat or type(y) is CountedFloat or type(z) is CountedFloat:
        result = math_originals.fma(x, y, z)  # fma(inf, 0.0, 1.0) raises an error, for example
        try:
            _TLS.flop_counts.FMA += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().FMA += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.fma(x, y, z)


def math_fmax(x: float, y: float, /) -> float | CountedFloat:
    """Return `math.fmax(x, y)`, counted as COMP.

    The compiled port compares the 2 values and selects 1 of them, which is the kind of work that COMP prices
    (rule 2 - fmax-shares-comp-weight). That entry also covers how `math.fmax` differs from the built-in
    `max`, and that the handling of NaN is not counted.

    No constant makes the call cheaper, because none leaves every x unchanged: `fmax(x, -inf)` is -inf for a
    NaN, and `fmax(x, nan)` turns a signaling NaN into a quiet one.
    """
    if type(x) is CountedFloat or type(y) is CountedFloat:
        result = math_originals.fmax(x, y)
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.fmax(x, y)


def math_fmin(x: float, y: float, /) -> float | CountedFloat:
    """Return `math.fmin(x, y)`, counted as COMP, for the same reasons as `math_fmax`."""
    if type(x) is CountedFloat or type(y) is CountedFloat:
        result = math_originals.fmin(x, y)
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.fmin(x, y)


def math_isnan(x: float, /) -> bool:
    """Return `math.isnan(x)`, counted as COMP.

    The compiled port computes `x != x`, which is true only for NaN
    (rule 3 - classifiers-price-their-question).
    """
    if type(x) is CountedFloat:
        result = math_originals.isnan(x)
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return result
    else:
        return math_originals.isnan(x)


def math_isinf(x: float, /) -> bool:
    """Return `math.isinf(x)`, counted as ABS + COMP.

    These are the operations of the formula `fabs(x) == inf`. Some compilers test the bits of x as an integer
    instead, but the cost model has 1 price for all compilers and CPUs
    (rule 3 - classifiers-price-their-question).
    """
    if type(x) is CountedFloat:
        result = math_originals.isinf(x)
        try:
            cnt: CountsTarget = _TLS.flop_counts
        except AttributeError:  # first counted op on this thread
            cnt: CountsTarget = _create_thread_state()
        cnt.ABS += 1
        cnt.COMP += 1
        return result
    else:
        return math_originals.isinf(x)


def math_isfinite(x: float, /) -> bool:
    """Return `math.isfinite(x)`, counted as ABS + COMP for the formula `fabs(x) < inf`; see `math_isinf`."""
    if type(x) is CountedFloat:
        result = math_originals.isfinite(x)
        try:
            cnt: CountsTarget = _TLS.flop_counts
        except AttributeError:  # first counted op on this thread
            cnt: CountsTarget = _create_thread_state()
        cnt.ABS += 1
        cnt.COMP += 1
        return result
    else:
        return math_originals.isfinite(x)


def math_isclose(a: float, b: float, **kwargs: float) -> bool:
    """Return `math.isclose(a, b)`, counted as SUB + 3 ABS + MUL + 3 COMP.

    These are the operations of the documented formula, where each `max` counts COMP:

        abs(a-b) <= max(rel_tol * max(abs(a), abs(b)), abs_tol)

    CPython can do more or less work than that, but the count is the same for every call
    (rule 3 - formula-price-is-fixed).

    The call also counts when only a tolerance is a `CountedFloat`.
    """
    # a negative tolerance raises an error, and so does an argument that is not a real number
    result = math_originals.isclose(a, b, **kwargs)
    if type(a) is CountedFloat or type(b) is CountedFloat or any(type(v) is CountedFloat for v in kwargs.values()):
        try:
            cnt: CountsTarget = _TLS.flop_counts
        except AttributeError:  # first counted op on this thread
            cnt: CountsTarget = _create_thread_state()
        cnt.SUB += 1
        cnt.ABS += 3
        cnt.MUL += 1
        cnt.COMP += 3
    return result


def math_isnormal(x: float, /) -> bool:
    """Return `math.isnormal(x)`, counted as ABS + 2 COMP for the formula `DBL_MIN <= fabs(x) <= DBL_MAX`.

    Both comparisons count for every x, although the same formula in Python stops after the first one when it
    is false (rule 3 - formula-price-is-fixed).
    """
    if type(x) is CountedFloat:
        result = math_originals.isnormal(x)
        try:
            cnt: CountsTarget = _TLS.flop_counts
        except AttributeError:  # first counted op on this thread
            cnt: CountsTarget = _create_thread_state()
        cnt.ABS += 1
        cnt.COMP += 2
        return result
    else:
        return math_originals.isnormal(x)


def math_issubnormal(x: float, /) -> bool:
    """Return `math.issubnormal(x)`, counted as ABS + 2 COMP for the formula `0.0 < fabs(x) < DBL_MIN`.

    As in `math_isnormal`, both comparisons count for every x.
    """
    if type(x) is CountedFloat:
        result = math_originals.issubnormal(x)
        try:
            cnt: CountsTarget = _TLS.flop_counts
        except AttributeError:  # first counted op on this thread
            cnt: CountsTarget = _create_thread_state()
        cnt.ABS += 1
        cnt.COMP += 2
        return result
    else:
        return math_originals.issubnormal(x)


def math_signbit(x: float, /) -> bool:
    """Return `math.signbit(x)`, counted as COMP.

    The formula `x < 0.0` would be wrong for -0.0. The formula `copysign(1.0, x) < 0.0` is right, but its
    `copysign` is only needed because a comparison treats -0.0 and 0.0 as equal, so only the comparison counts
    (rule 3 - classifiers-price-their-question).
    """
    if type(x) is CountedFloat:
        result = math_originals.signbit(x)
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return result
    else:
        return math_originals.signbit(x)


# ==================================================================================================
#  Table of the replacements
# ==================================================================================================
# This table holds only functions that this Python version has, so a loop over the table needs no version check.
FIXED_COUNT_REPLACEMENTS: dict[str, Callable[..., object]] = {
    "sqrt": math_sqrt,
    "cbrt": math_cbrt,
    "log2": math_log2,
    "log10": math_log10,
    "exp": math_exp,
    "exp2": math_exp2,
    "sin": math_sin,
    "cos": math_cos,
    "tan": math_tan,
    "asin": math_asin,
    "acos": math_acos,
    "atan": math_atan,
    "atan2": math_atan2,
    "expm1": math_expm1,
    "log1p": math_log1p,
    "fmod": math_fmod,
    "remainder": math_remainder,
    "fabs": math_fabs,
    "sinh": math_sinh,
    "cosh": math_cosh,
    "tanh": math_tanh,
    "asinh": math_asinh,
    "acosh": math_acosh,
    "atanh": math_atanh,
    "gamma": math_gamma,
    "lgamma": math_lgamma,
    "erf": math_erf,
    "erfc": math_erfc,
    "degrees": math_degrees,
    "radians": math_radians,
    "copysign": math_copysign,
    "isnan": math_isnan,
    "isinf": math_isinf,
    "isfinite": math_isfinite,
    "isclose": math_isclose,
}
if hasattr(math, "fma"):
    FIXED_COUNT_REPLACEMENTS["fma"] = math_fma
if hasattr(math, "fmax"):
    FIXED_COUNT_REPLACEMENTS["fmax"] = math_fmax
if hasattr(math, "fmin"):
    FIXED_COUNT_REPLACEMENTS["fmin"] = math_fmin
if hasattr(math, "isnormal"):
    FIXED_COUNT_REPLACEMENTS["isnormal"] = math_isnormal
if hasattr(math, "issubnormal"):
    FIXED_COUNT_REPLACEMENTS["issubnormal"] = math_issubnormal
if hasattr(math, "signbit"):
    FIXED_COUNT_REPLACEMENTS["signbit"] = math_signbit
