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
def math_sqrt(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.sqrt(x)  # compute first: domain error (x < 0) raises before counting
        try:
            _TLS.flop_counts.SQRT += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().SQRT += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.sqrt(x)


def math_cbrt(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.cbrt(x)
        try:
            _TLS.flop_counts.CBRT += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().CBRT += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.cbrt(x)


def math_log2(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.log2(x)  # compute first: domain error (x <= 0) raises before counting
        try:
            _TLS.flop_counts.LOG2 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().LOG2 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.log2(x)


def math_log10(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.log10(x)  # compute first: domain error (x <= 0) raises before counting
        try:
            _TLS.flop_counts.LOG10 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().LOG10 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.log10(x)


def math_exp(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.exp(x)  # compute first: exp overflows (OverflowError) before counting
        try:
            _TLS.flop_counts.EXP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().EXP += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.exp(x)


def math_exp2(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.exp2(x)  # compute first: exp2 overflows (OverflowError) before counting
        try:
            _TLS.flop_counts.EXP2 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().EXP2 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.exp2(x)


def math_sin(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.sin(x)  # compute first: sin(±inf) raises (ValueError) before counting
        try:
            _TLS.flop_counts.SIN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().SIN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.sin(x)


def math_cos(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.cos(x)  # compute first: cos(±inf) raises (ValueError) before counting
        try:
            _TLS.flop_counts.COS += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COS += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.cos(x)


def math_tan(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.tan(x)  # compute first: tan(±inf) raises (ValueError) before counting
        try:
            _TLS.flop_counts.TAN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().TAN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.tan(x)


def math_asin(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.asin(x)  # compute first: domain errors raise before anything is counted
        try:
            _TLS.flop_counts.ASIN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ASIN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.asin(x)


def math_acos(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.acos(x)  # compute first: domain errors raise before anything is counted
        try:
            _TLS.flop_counts.ACOS += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ACOS += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.acos(x)


def math_atan(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.atan(x)
        try:
            _TLS.flop_counts.ATAN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ATAN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.atan(x)


def math_atan2(y: float, x: float) -> float | CountedFloat:
    if type(y) is CountedFloat or type(x) is CountedFloat:
        result = math_originals.atan2(y, x)
        try:
            _TLS.flop_counts.ATAN2 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ATAN2 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.atan2(y, x)


def math_expm1(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.expm1(x)  # compute first: expm1 overflows (OverflowError) before counting
        try:
            _TLS.flop_counts.EXPM1 += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().EXPM1 += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.expm1(x)


def math_log1p(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.log1p(x)  # compute first: domain error (x <= -1) raises before counting
        try:
            _TLS.flop_counts.LOG1P += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().LOG1P += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.log1p(x)


def math_fmod(x: float, y: float) -> float | CountedFloat:
    if type(x) is CountedFloat or type(y) is CountedFloat:
        result = math_originals.fmod(x, y)  # compute first: fmod(x, 0) raises before anything is counted
        try:
            _TLS.flop_counts.FMOD += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().FMOD += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.fmod(x, y)


def math_remainder(x: float, y: float) -> float | CountedFloat:
    if type(x) is CountedFloat or type(y) is CountedFloat:
        result = math_originals.remainder(x, y)  # compute first: remainder(x, 0) raises before anything is counted
        try:
            _TLS.flop_counts.REMAINDER += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().REMAINDER += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.remainder(x, y)


def math_fabs(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.fabs(x)
        try:
            _TLS.flop_counts.ABS += 1  # same FABS/ANDPD instruction as abs(); reuses FlopType.ABS
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ABS += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.fabs(x)


def math_sinh(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.sinh(x)  # compute first: sinh overflows (OverflowError) before counting
        try:
            _TLS.flop_counts.SINH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().SINH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.sinh(x)


def math_cosh(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.cosh(x)  # compute first: cosh overflows (OverflowError) before counting
        try:
            _TLS.flop_counts.COSH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COSH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.cosh(x)


def math_tanh(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.tanh(x)
        try:
            _TLS.flop_counts.TANH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().TANH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.tanh(x)


def math_asinh(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.asinh(x)
        try:
            _TLS.flop_counts.ASINH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ASINH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.asinh(x)


def math_acosh(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.acosh(x)  # compute first: domain error (x < 1) raises before counting
        try:
            _TLS.flop_counts.ACOSH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ACOSH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.acosh(x)


def math_atanh(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.atanh(x)  # compute first: domain error (|x| >= 1) raises before counting
        try:
            _TLS.flop_counts.ATANH += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ATANH += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.atanh(x)


def math_gamma(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.gamma(
            x
        )  # compute first: gamma's poles (0, -1, -2, ...) and overflow raise before counting
        try:
            _TLS.flop_counts.GAMMA += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().GAMMA += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.gamma(x)


def math_lgamma(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.lgamma(x)  # compute first: lgamma's poles raise before counting
        try:
            _TLS.flop_counts.LGAMMA += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().LGAMMA += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.lgamma(x)


def math_erf(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.erf(x)
        try:
            _TLS.flop_counts.ERF += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ERF += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.erf(x)


def math_erfc(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.erfc(x)
        try:
            _TLS.flop_counts.ERFC += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ERFC += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.erfc(x)


def math_degrees(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.degrees(x)
        try:
            _TLS.flop_counts.MUL += 1  # x * (180/pi), the constant folded at compile time
        except AttributeError:  # first counted op on this thread
            _create_thread_state().MUL += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.degrees(x)


def math_radians(x: float) -> float | CountedFloat:
    if type(x) is CountedFloat:
        result = math_originals.radians(x)
        try:
            _TLS.flop_counts.MUL += 1  # x * (pi/180), the constant folded at compile time
        except AttributeError:  # first counted op on this thread
            _create_thread_state().MUL += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.radians(x)


def math_copysign(x: float, y: float) -> float | CountedFloat:
    if type(x) is CountedFloat or type(y) is CountedFloat:
        result = math_originals.copysign(x, y)
        try:
            _TLS.flop_counts.COPYSIGN += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COPYSIGN += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.copysign(x, y)


def math_fmax(x: float, y: float, /) -> float | CountedFloat:
    """Patch math.fmax: stdlib contract (NaN-quieting maximum), counted as one COMP.

    A port emits the IEEE max instruction (ARM's `fmaxnm`) — one instruction of the same
    compare-select class the COMP weight measures, so the weight is reused, as `math.fabs`
    reuses ABS. The builtin `max` shares that price while being a different value function:
    a comparison chain returning whichever operand survives, order-dependent under NaN,
    where fmax is the NaN-quieting selection. Stated gap: the NaN-quieting clause is a
    guard, and guards go unpriced, so one COMP is charged on every regime.

    No constant fold applies at any operand value. The candidates all fail the sign- and
    nan-exactness test: `fmax(x, -inf)` is `x` for every x except a NaN, where it is `-inf`,
    and `fmax(x, nan)` leaves a signaling NaN quieted rather than untouched.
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
    """Patch math.fmin: stdlib contract (NaN-quieting minimum), counted as one COMP.

    The mirror of math_fmax in every respect — same canonical compare-and-select, same
    unpriced NaN guard, same absence of folds.
    """
    if type(x) is CountedFloat or type(y) is CountedFloat:
        result = math_originals.fmin(x, y)
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.fmin(x, y)


def math_isnan(x: float) -> bool:
    """Patch math.isnan: counted as the one FP self-compare a port emits.

    The C classifier compiles to `ucomisd x, x` / `fcmp d, d` plus a flag read on both priced
    architectures — exactly the compare-and-select machinery the COMP weight measures, and the
    machine work of the counted spelling `x != x`.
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


def math_isinf(x: float) -> bool:
    """Patch math.isinf: counted ABS + COMP, the FP-canonical `fabs(x) == inf`.

    Priced from the FP-canonical form even though some compilers lower the classifier to integer
    bit tests on some targets: the model prices one instruction stream for every architecture,
    and a value-level FP operation keeps its price whatever bit tricks implement it (the same
    stance as copysign's benchmarked weight).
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


def math_isfinite(x: float) -> bool:
    """Patch math.isfinite: counted ABS + COMP, the FP-canonical `fabs(x) < inf`.

    Same pricing stance as isinf: the FP-canonical instruction stream, whatever
    integer-domain lowering a particular compiler picks.
    """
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
    """Patch math.isclose: counted as the transcription of its documented defining formula.

    The stdlib contract is `abs(a-b) <= max(rel_tol * max(abs(a), abs(b)), abs_tol)`, which
    transcribes symbol by symbol (max -> COMP, the model's min/max price) to
    SUB + 3 ABS + MUL + 3 COMP — fixed per call by construction, charged whatever branch the
    implementation actually takes. Stated gaps under the cost model's formula rule: the
    `a == b` and infinity guards, the `||` short-circuit savings, and the implementation's
    weak-test respelling (CPython multiplies twice, `fabs(rel_tol*b)` and `fabs(rel_tol*a)`,
    where the formula's max-then-multiply does once). Tolerances arrive by keyword (mirrored
    here), and a CountedFloat anywhere among the operands counts the call.
    """
    # computed first: a non-numeric operand or negative tolerance raises before counting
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
    """Patch math.isnormal: counted ABS + 2 COMP, the FP-canonical `DBL_MIN <= fabs(x) <= DBL_MAX`.

    Same pricing stance as isinf and isfinite: the FP-canonical instruction stream, whatever
    integer-domain lowering a particular compiler picks. The upper bound is isfinite's own
    test, so isnormal prices as isfinite plus the one comparison that separates normals from
    subnormals, with the magnitude taken once. Stated gap: the price is fixed per call because
    the port is branchless, so it over-charges the Python spelling on every input where the
    chained comparison short-circuits (zeros, subnormals and NaN stop after one compare).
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
    """Patch math.issubnormal: counted ABS + 2 COMP, the FP-canonical `0.0 < fabs(x) < DBL_MIN`.

    The mirror of isnormal on the other side of the same boundary: one magnitude and two
    bounds, the lower one excluding zero (which is neither normal nor subnormal). Its stated
    gap is isnormal's — fixed per call against a spelling that short-circuits on zeros and NaN.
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
    """Patch math.signbit: counted as one COMP, the price of reading one bool off one float.

    Alone among the classifiers this one has no FP decomposition to transcribe. `x < 0.0` is
    not it — `signbit(-0.0)` is True where the comparison is False — and the only faithful
    float spelling, `copysign(1.0, x) < 0.0`, needs its copysign solely to make the sign
    visible to a comparison. That copysign is machinery the spelling needs, not work the
    operation does, so it is not priced; what remains is the float-domain exit every classifier
    pays for materializing its bool.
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
