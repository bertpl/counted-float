"""Each function in this module replaces a `math` function whose flops depend on its arguments.

- `math.log` and `math.pow` count fewer or cheaper flops for some constant arguments. A constant argument is
  one that is not a `CountedFloat`.
- `math.hypot`, `math.dist`, `math.prod`, `math.fsum` and `math.sumprod` count flops by the length of their
  inputs.

As in `math_replacements_fixed_count`, a replacement counts only when its arguments include a `CountedFloat`,
tests this with `type(x) is CountedFloat`, and calls the original function before it counts. That module gives
the reasons, and explains the terms in the docstrings below.

`ARGUMENT_DEPENDENT_REPLACEMENTS` lists the replacements, and `math_patching` puts them into `math`.
"""

from __future__ import annotations

import sys
from numbers import Real
from typing import TYPE_CHECKING

from . import math_originals
from .constant_folding import count_pow_with_constant_base, count_pow_with_constant_exponent
from .counted_float import CountedFloat
from .thread_counter import _TLS, _create_thread_state

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from .thread_counter import CountsTarget

# This default marks a call of `math_log` without a base. None can't mark it, because `math.log(x, None)`
# raises a TypeError.
_NO_BASE = object()


# ==================================================================================================
#  Replacements
# ==================================================================================================
def math_log(  # noqa: C901 -- branches mirror the per-log-variant counting rules
    x: float,
    base: float = _NO_BASE,  # ty: ignore[invalid-parameter-default] -- sentinel mirrors math.log's omittable base
    /,
) -> float | CountedFloat:
    """Return `math.log(x)` or `math.log(x, base)`, counted by the kind of base.

    - no base: LOG
    - a constant base of 2 or 10: LOG2 or LOG10, because the compiled port calls `log2` or `log10`
    - any other constant base: LOG + MUL, because the compiled port computes `log(x) * C`, with the constant
      `C = 1/log(base)`. If C is 1.0, as for base `math.e`, only LOG counts. If C is -1.0, MINUS replaces MUL.
    - a `CountedFloat` base: LOG + DIV, and another LOG if x is a `CountedFloat` too, because the compiled
      port computes `log(x) / log(base)`

    The entry log-constant-base-folds of docs/cost_model_interpretations.md gives the reasons.
    """
    if base is _NO_BASE:
        if type(x) is CountedFloat:
            result = math_originals.log(x)  # x <= 0 raises an error
            try:
                _TLS.flop_counts.LOG += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().LOG += 1
            return float.__new__(CountedFloat, result)
        else:
            return math_originals.log(x)
    # x <= 0, base <= 0 or a base of 1 raises an error
    result = math_originals.log(x, base)
    if not (type(x) is CountedFloat or type(base) is CountedFloat):
        # This returns before the lookup of the counts, which would create the state of a thread that never
        # counted.
        return result
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    try:
        base_as_float = float(base)
    except OverflowError:
        # The original function accepts an int base that is too large for a float. Infinity can replace that
        # base here, because the branches below count LOG + MUL for either base.
        base_as_float = float("inf")
    if type(base) is CountedFloat:
        cnt.note("runtime base -> log(x)/log(base)")
        if type(x) is CountedFloat:
            cnt.LOG += 1
        cnt.LOG += 1
        cnt.DIV += 1
    elif base_as_float == 2.0:
        if type(x) is CountedFloat:
            cnt.note("const base 2 -> log2")
            cnt.LOG2 += 1
    elif base_as_float == 10.0:
        if type(x) is CountedFloat:
            cnt.note("const base 10 -> log10")
            cnt.LOG10 += 1
    else:
        if type(x) is CountedFloat:
            # C is 1/log(base). Whether C is exactly 1.0 or -1.0 depends on the C library, so the value of
            # log(base) on this computer decides.
            log_of_base = math_originals.log(base_as_float)
            if log_of_base == 1.0:
                cnt.note("const base -> log(x); the 1/log(base) multiplier is 1.0 and folds away")
                cnt.LOG += 1
            elif log_of_base == -1.0:
                cnt.note("const base -> log(x) * -1.0 -> sign flip")
                cnt.LOG += 1
                cnt.MINUS += 1
            else:
                cnt.note("const base -> log(x) * 1/log(base)")
                cnt.LOG += 1
                cnt.MUL += 1
    return float.__new__(CountedFloat, result)


def math_pow(x: float, y: float, /) -> float | CountedFloat:
    """Return `math.pow(x, y)`, counted like `x ** y`; see `CountedFloat.__pow__` and `CountedFloat.__rpow__`.

    A negative finite x with a fractional y raises a ValueError, where `x ** y` returns a complex number.
    """
    if type(x) is CountedFloat or type(y) is CountedFloat:
        # a negative finite x with a fractional y raises an error, for example
        result = math_originals.pow(x, y)
        if type(x) is CountedFloat and type(y) is CountedFloat:
            try:
                _TLS.flop_counts.POW += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().POW += 1
        elif type(x) is CountedFloat:
            if float(y) == 0.0:
                return result  # the result is the constant 1.0, as in `CountedFloat.__pow__`
            count_pow_with_constant_exponent(y)
        else:
            if float(x) == 1.0:
                return result  # the result is the constant 1.0, as in `CountedFloat.__rpow__`
            count_pow_with_constant_base(x)
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.pow(x, y)


def math_hypot(*coordinates: float) -> float | CountedFloat:
    """Return `math.hypot(*coordinates)`, counted by the number of coordinates.

    - 1: ABS, because the result is `|x|`
    - 2 or more: HYPOT, plus HYPOT_XARG for each coordinate after the second. These 2 flop types price an
      algorithm that avoids an overflow of the squares, as CPython's does (rule 2 - measurement-fallbacks).
    """
    if not any(type(c) is CountedFloat for c in coordinates):
        return math_originals.hypot(*coordinates)
    result = math_originals.hypot(*coordinates)
    n = len(coordinates)
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    if n == 1:
        cnt.ABS += 1
    else:
        cnt.HYPOT += 1
        if n > 2:
            cnt.HYPOT_XARG += n - 2
    return float.__new__(CountedFloat, result)


def math_dist(p: Iterable[float], q: Iterable[float], /) -> float | CountedFloat:
    """Return `math.dist(p, q)`, counted by the number of dimensions.

    - 1: SUB + ABS, because the result is `|p[0] - q[0]|`
    - 2 or more: DIST, plus DIST_XARG for each dimension after the second. These 2 flop types price an
      algorithm that avoids an overflow of the squares, as CPython's does (rule 2 - measurement-fallbacks).

    An iterator can only be read once, so p and q are copied into lists.
    """
    p_seq = list(p)
    q_seq = list(q)
    # unequal lengths raise an error, and so does an element that is not a real number
    result = math_originals.dist(p_seq, q_seq)
    if not any(type(c) is CountedFloat for c in (*p_seq, *q_seq)):
        return result
    n = len(p_seq)
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    if n == 1:
        cnt.SUB += 1
        cnt.ABS += 1
    else:
        cnt.DIST += 1
        if n > 2:
            cnt.DIST_XARG += n - 2
    return float.__new__(CountedFloat, result)


def math_prod(iterable: Iterable[float], /, *, start: float = 1) -> object:
    """Return `math.prod(iterable, start=start)`, counted as n - 1 MUL for n elements.

    The compiled port starts with the first element, so it needs 1 multiplication less than there are
    elements. It needs n when `start` is a `CountedFloat`, or a constant other than 1.

    An element of 1.0 counts too, unlike a constant 1.0 in `x * 1.0`, because a loop multiplies by every
    element, whatever its value (rule 1 - loops-do-not-fold).

    If an element or `start` is, for example, a complex number or a `timedelta`, the result is not a real
    number. Such a result is outside the cost model, so it is returned unchanged and counts nothing.

    Raises:
        TypeError: If a `CountedFloat` is among the arguments and the result is a numpy array.
    """
    values = list(iterable)
    if type(start) is not CountedFloat and not any(type(v) is CountedFloat for v in values):
        # the elements are passed on unchanged, so the product of ints stays an int
        return math_originals.prod(values, start=start)
    # The elements are converted to plain floats, because the original function uses the `*` operator, which
    # would count for a `CountedFloat`.
    plain_values = [float(v) if type(v) is CountedFloat else v for v in values]
    if type(start) is CountedFloat:
        plain_start = float(start)
    else:
        plain_start = start
    # a string element raises an error, for example
    result = math_originals.prod(plain_values, start=plain_start)
    # `_is_real_number` raises a TypeError for a numpy array. A float is the usual case, and the test for it
    # avoids the cost of the call.
    if not isinstance(result, float) and not _is_real_number(result):
        return result
    # Converting the result to a float can raise an error, and a call that fails must count nothing, so the
    # conversion comes before the counting.
    counted_result = float.__new__(CountedFloat, result)
    opens_with_multiply = type(start) is CountedFloat or start != 1
    if opens_with_multiply:
        n_muls = len(values)
    else:
        n_muls = len(values) - 1
    # adding 0 would print a line with a count of 0 at Verbosity.INFO
    if n_muls:
        try:
            _TLS.flop_counts.MUL += n_muls
        except AttributeError:  # first counted op on this thread
            _create_thread_state().MUL += n_muls
    return counted_result


def math_fsum(seq: Iterable[float], /) -> float | CountedFloat:
    """Return `math.fsum(seq)`, counted as n - 1 ADD for n elements.

    The original function also does extra work to compensate for rounding errors. That work is not counted,
    because it depends on the values (rule 3 - formula-price-is-fixed). To count the flops of a compensated
    sum, write it out with operators, for example as a Kahan sum.
    """
    values = list(seq)
    result = math_originals.fsum(values)
    if not any(type(v) is CountedFloat for v in values):
        return result
    n_adds = len(values) - 1
    # adding 0 would print a line with a count of 0 at Verbosity.INFO
    if n_adds:
        try:
            _TLS.flop_counts.ADD += n_adds
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ADD += n_adds
    return float.__new__(CountedFloat, result)


def math_sumprod(p: Iterable[float], q: Iterable[float], /) -> object:
    """Return `math.sumprod(p, q)`, counted as SUMPROD, plus SUMPROD_XELEM for each element after the second.

    These 2 flop types price the extended-precision algorithm of the original function
    (rule 2 - measurement-fallbacks). That function switches to a less exact algorithm when an element is an
    instance of a subclass of `float`. Each `CountedFloat` is therefore converted to a plain float first.

    An iterator can only be read once, so p and q are copied into lists.

    If an element is, for example, a complex number, the result is not a real number. Such a result is outside
    the cost model, so it is returned unchanged and counts nothing.

    Raises:
        TypeError: If a `CountedFloat` is among the elements and the result is a numpy array.
    """
    p_values = list(p)
    q_values = list(q)
    if not any(type(v) is CountedFloat for v in (*p_values, *q_values)):
        # the elements are passed on unchanged, so the result for ints stays an int
        return math_originals.sumprod(p_values, q_values)
    p_plain = [float(v) if type(v) is CountedFloat else v for v in p_values]
    q_plain = [float(v) if type(v) is CountedFloat else v for v in q_values]
    # unequal lengths raise an error, and so does a string element, for example
    result = math_originals.sumprod(p_plain, q_plain)
    # `_is_real_number` raises a TypeError for a numpy array. A float is the usual case, and the test for it
    # avoids the cost of the call.
    if not isinstance(result, float) and not _is_real_number(result):
        return result
    # Converting the result to a float can raise an error, and a call that fails must count nothing, so the
    # conversion comes before the counting.
    counted_result = float.__new__(CountedFloat, result)
    n = len(p_values)
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    cnt.SUMPROD += 1
    if n > 2:
        cnt.SUMPROD_XELEM += n - 2
    return counted_result


# ==================================================================================================
#  Helpers
# ==================================================================================================
def _is_real_number(result: object) -> bool:
    """Return whether the result of `math.prod` or `math.sumprod` is a real number.

    Raises:
        TypeError: If the result is a numpy array. The operators of `CountedFloat` refuse a numpy array too,
            because an uncounted result would go unnoticed.
    """
    # numpy is an optional dependency, so it is not imported here. Without these 2 attributes, numpy is not
    # imported, or another thread is still importing it, and the result can't be a numpy object.
    numpy = sys.modules.get("numpy")
    if hasattr(numpy, "ndarray") and hasattr(numpy, "timedelta64"):
        if isinstance(result, numpy.ndarray):
            raise TypeError("math.prod and math.sumprod cannot combine a CountedFloat with a numpy array")
        if isinstance(result, numpy.timedelta64):
            # timedelta64 is a subclass of numpy's signedinteger, so the `Real` test below would accept it
            return False
    return isinstance(result, Real)


# ==================================================================================================
#  Table of the replacements
# ==================================================================================================
ARGUMENT_DEPENDENT_REPLACEMENTS: dict[str, Callable[..., object]] = {
    "log": math_log,
    "pow": math_pow,
    "hypot": math_hypot,
    "dist": math_dist,
    "prod": math_prod,
    "fsum": math_fsum,
    "sumprod": math_sumprod,
}
