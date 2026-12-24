"""Each function in this module replaces a `math` function whose flops depend on its arguments.

- `math.log`, `math.pow` and `math.fma` count fewer or cheaper flops for some constant arguments.
- `math.hypot`, `math.dist`, `math.prod`, `math.fsum` and `math.sumprod` count more flops for longer inputs,
  except that `math.sumprod` counts the same for 1 and 2 elements. `math.prod` counts 1 more multiplication
  when its `start` argument is a `CountedFloat` or differs from 1.

As in `math_replacements_fixed_count`, a replacement counts only when its arguments include a `CountedFloat`,
and calls the original function before it counts.

`ARGUMENT_DEPENDENT_REPLACEMENTS` lists the replacements, and `math_patching` puts them into `math`.
"""

from __future__ import annotations

import math
from math import copysign as _copysign  # the raw builtin: math.copysign is patched inside contexts
from typing import TYPE_CHECKING

from . import math_originals
from .constant_folding import count_pow_with_constant_base, count_pow_with_constant_exponent
from .counted_float import CountedFloat
from .thread_counter import _TLS, _create_thread_state

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from .thread_counter import CountsTarget

# sentinel for math_log's optional base argument; the stdlib signature is math.log(x[, base]),
# where omitting base is not the same as passing any real value (and None is rejected)
_NO_BASE = object()


# ==================================================================================================
#  Replacements
# ==================================================================================================
def math_log(  # noqa: C901 -- branches mirror the per-log-variant counting rules
    x: float,
    base: float = _NO_BASE,  # ty: ignore[invalid-parameter-default] -- sentinel mirrors math.log's omittable base
) -> float | CountedFloat:
    """Patch math.log: stdlib contract (optional base), with flop classification per log variant.

    Flop classification for the base treats any constant (non-CountedFloat) base as a
    compile-time constant, folded by value (as everywhere in the counting model), mirroring
    CountedFloat.__pow__ / __rpow__:
      - base omitted           -> LOG
      - constant base 2 / 10   -> LOG2 / LOG10 (a compiled port calls log2/log10 directly)
      - other constant base    -> LOG + MUL (a port computes log(x) * C, with C = 1/log(base)
                                  folded at compile time); C is itself a constant, so the
                                  identity folds apply to the multiply: C = 1.0 (base e on a
                                  libm that rounds log(e) to exactly 1.0) drops it, C = -1.0
                                  makes it a bare sign flip (MINUS)
      - CountedFloat base      -> genuinely runtime: a port computes log(x)/log(base), so
                                  LOG per CountedFloat operand + DIV
    As everywhere in the counting model, only operations touching CountedFloat values are counted:
    any runtime input to the counted algorithm should itself be a CountedFloat; whatever remains a
    plain float is by definition not part of the core algorithm and/or precomputable.
    """
    if base is _NO_BASE:
        if type(x) is CountedFloat:
            result = math_originals.log(x)  # compute first: domain error (x <= 0) raises before counting
            try:
                _TLS.flop_counts.LOG += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().LOG += 1
            return float.__new__(CountedFloat, result)
        else:
            return math_originals.log(x)
    # computed first: raises per stdlib contract before anything is counted
    result = math_originals.log(x, base)
    if not (type(x) is CountedFloat or type(base) is CountedFloat):
        # settle the uncountable case before touching the counter: fetching it on a thread that
        # counted nothing would allocate that thread's state for no reason
        return result
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    if type(base) is CountedFloat:
        cnt.note("runtime base -> log(x)/log(base)")
        if type(x) is CountedFloat:
            cnt.LOG += 1
        cnt.LOG += 1
        cnt.DIV += 1
    elif float(base) == 2.0:
        if type(x) is CountedFloat:
            cnt.note("const base 2 -> log2")
            cnt.LOG2 += 1
    elif float(base) == 10.0:
        if type(x) is CountedFloat:
            cnt.note("const base 10 -> log10")
            cnt.LOG10 += 1
    else:
        if type(x) is CountedFloat:
            # the port precomputes C = 1/log(base) and multiplies by it; a C of exactly +/-1.0
            # identity-folds like any constant multiplier. Computing log(base) here mirrors that
            # compile-time evaluation — as for every fold, the observed value decides
            log_of_base = math_originals.log(float(base))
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
    # the guard above already established that at least one operand is counted
    return float.__new__(CountedFloat, result)


def math_pow(x: float, y: float) -> float | CountedFloat:
    """Patch math.pow: stdlib contract (always-float result, ValueError on domain errors).

    Flop classification is identical to the x**y form (strength reduction for hardcoded int
    exponents/bases; int operands are compile-time constants and add no I2F) — see
    CountedFloat.__pow__ / __rpow__.
    """
    if type(x) is CountedFloat or type(y) is CountedFloat:
        # computed first: math.pow raises ValueError on domain errors (e.g. negative base with
        # fractional exponent) and then nothing should be counted
        result = math_originals.pow(x, y)
        if type(x) is CountedFloat and type(y) is CountedFloat:
            try:
                _TLS.flop_counts.POW += 1  # genuinely runtime base and exponent
            except AttributeError:  # first counted op on this thread
                _create_thread_state().POW += 1
        elif type(x) is CountedFloat:
            if float(y) == 0.0:
                return result  # pow(x, 0) is 1.0 for every x: the port's constant, plain and uncounted
            count_pow_with_constant_exponent(y)
        else:
            if float(x) == 1.0:
                return result  # pow(1, y) is 1.0 for every y: the port's constant, plain and uncounted
            count_pow_with_constant_base(x)
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.pow(x, y)


def math_fma(x: float, y: float, z: float) -> float | CountedFloat:
    """Patch math.fma: stdlib contract (fused multiply-add, a single rounding).

    This is the one place a fusion is observable from Python, so it is the one place it can be
    counted; `a*b + c` written as operators is invisible to the interpreter and stays MUL + ADD.

    Flop classification follows the constant-folding convention, treating any non-CountedFloat
    operand as a compile-time constant:
      - two constant multiplicands -> their product folds, leaving a compiled port with a bare
                                      add on the remaining runtime value -> ADD; a product of
                                      exactly -0.0 folds the add away too (z + (-0.0) is z for
                                      every z — rule 1 - fma-stays-as-written) and counts nothing, where
                                      a +0.0 product keeps the ADD ((-0.0) + 0.0 is +0.0)
      - any other counted operand  -> the port emits one fused instruction -> FMA
    Once an fma survives, constant *values* are never inspected: the explicit call is the author
    asking for the fused instruction, and it stays fused.
    """
    if type(x) is CountedFloat or type(y) is CountedFloat or type(z) is CountedFloat:
        # computed first: math.fma raises ValueError on invalid operand combinations
        # (e.g. fma(inf, 0.0, z)) and then nothing should be counted
        result = math_originals.fma(x, y, z)
        if type(x) is CountedFloat or type(y) is CountedFloat:
            try:
                _TLS.flop_counts.FMA += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().FMA += 1
        else:
            product = x * y  # the constant a compiled port folds at compile time (both multiplicands are plain)
            if product == 0.0 and _copysign(1.0, product) < 0.0:
                # a -0.0 product leaves z + (-0.0), which is z for every z, so the port emits
                # nothing — the same sign-exact identity fold as a written -0.0 addend
                return float.__new__(CountedFloat, result)
            try:
                _TLS.flop_counts.ADD += 1  # x*y is a constant product; only the add survives folding
            except AttributeError:  # first counted op on this thread
                _create_thread_state().ADD += 1
        return float.__new__(CountedFloat, result)
    else:
        return math_originals.fma(x, y, z)


def math_hypot(*coordinates: float) -> float | CountedFloat:
    """Patch math.hypot: stdlib contract (n-ary since Python 3.8), counted per arity.

    Counted as the real overflow-safe algorithm the call executes, at every arity:
      - 2+ coordinates -> HYPOT + (n-2) HYPOT_XARG: the benchmarked 2-argument base cost plus
                          the measured per-extra-coordinate slope of the scaled algorithm
      - 1 coordinate   -> ABS: it computes |x|, and a port emits fabs
    A 2-argument call counts exactly one HYPOT, unchanged from when that was the only
    benchmarked form.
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


def math_dist(p: Iterable[float], q: Iterable[float]) -> float | CountedFloat:
    """Patch math.dist: stdlib contract, counted as the overflow-safe algorithm it executes.

    Counted as DIST + (n-2) DIST_XARG for n-dimensional inputs: the benchmarked 2-D base cost
    (which carries the per-coordinate subtractions in its offset) plus the measured
    per-extra-coordinate slope. 1-D inputs count SUB + ABS instead: the call computes
    |p0 - q0| through the same single-coordinate shortcut 1-argument hypot takes, so the
    port pays the subtract and the fabs, not the scaled 2-D machinery. Iterator inputs are
    materialized up front (the stdlib accepts them too), so the coordinates can be inspected
    after computing the result.
    """
    p_seq = list(p)
    q_seq = list(q)
    # computed first: raises per stdlib contract (unequal lengths, non-numbers) before counting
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


def math_prod(iterable: Iterable[float], /, *, start: float = 1) -> float | CountedFloat:
    """Patch math.prod: stdlib contract, counted as the multiply loop a port emits.

    Counts n-1 MUL for n elements, and n when `start` is a CountedFloat (a runtime value, so
    its multiply is real) or differs from 1: a port seeds its accumulator from the first
    element, so only a start the port cannot fold opens the loop with a multiply. No element
    folds, unlike the constant folds of rule 1 — see loops-do-not-fold in docs/cost_model_interpretations.md.

    Inputs without any CountedFloat are delegated wholesale, preserving int-exactness.
    """
    values = list(iterable)
    if type(start) is not CountedFloat and not any(type(v) is CountedFloat for v in values):
        return math_originals.prod(values, start=start)
    # unboxed first: the original's own multiplications would otherwise register counts of their own
    plain_values = [float(v) if type(v) is CountedFloat else v for v in values]
    if type(start) is CountedFloat:
        plain_start = float(start)
    else:
        plain_start = start
    # computed first: raises per stdlib contract (non-numeric elements) before anything is counted
    result = math_originals.prod(plain_values, start=plain_start)
    opens_with_multiply = type(start) is CountedFloat or start != 1
    if opens_with_multiply:
        n_muls = len(values)
    else:
        n_muls = len(values) - 1
    if n_muls:
        try:
            _TLS.flop_counts.MUL += n_muls
        except AttributeError:  # first counted op on this thread
            _create_thread_state().MUL += n_muls
    return float.__new__(CountedFloat, result)


def math_fsum(seq: Iterable[float]) -> float | CountedFloat:
    """Patch math.fsum: stdlib contract (Shewchuk exact summation), counted as (n-1) ADD.

    Counts the mathematical reduction, knowingly under-counting fsum's compensation machinery:
    the exact-summation partials grow and shrink with the data, so the real cost has no per-call
    constant to price — cost-model rule 3, input-dependent cost
    (docs/cost_model_rules.md). A prototype that wants compensation costed can write Kahan out in
    operators and have it counted exactly. The value is computed by the original, so fsum's
    exactness is untouched.
    """
    values = list(seq)
    result = math_originals.fsum(values)
    if not any(type(v) is CountedFloat for v in values):
        return result
    try:
        _TLS.flop_counts.ADD += len(values) - 1
    except AttributeError:  # first counted op on this thread
        _create_thread_state().ADD += len(values) - 1
    return float.__new__(CountedFloat, result)


def math_sumprod(p: Iterable[float], q: Iterable[float], /) -> float | CountedFloat:
    """Patch math.sumprod: stdlib contract, counted as the extended-precision algorithm it runs.

    CPython's compensated (TripleLength) accumulation is gated on exact-float elements, so
    counted inputs are unboxed to plain floats before delegating — a CountedFloat anywhere in
    the inputs would silently reroute the whole call to the generic object path, computing the
    *naive* sum of products. Counted as SUMPROD + (n-2) SUMPROD_XELEM for n-element inputs:
    the benchmarked 2-element base (close-out included) plus the measured per-extra-element
    slope; a 1-element call counts the base alone. Both iterables are materialized up front
    (the stdlib accepts one-shot iterators too), and inputs without any CountedFloat are
    delegated to the original wholesale (preserving its int-exactness and fast paths).
    """
    p_values = list(p)
    q_values = list(q)
    if not any(type(v) is CountedFloat for v in (*p_values, *q_values)):
        return math_originals.sumprod(p_values, q_values)
    p_plain = [float(v) if type(v) is CountedFloat else v for v in p_values]
    q_plain = [float(v) if type(v) is CountedFloat else v for v in q_values]
    # computed first: raises per stdlib contract (unequal lengths, non-numbers) before counting
    result = math_originals.sumprod(p_plain, q_plain)
    n = len(p_values)
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    cnt.SUMPROD += 1
    if n > 2:
        cnt.SUMPROD_XELEM += n - 2
    return float.__new__(CountedFloat, result)


# ==================================================================================================
#  Table of the replacements
# ==================================================================================================
# This table holds only functions that this Python version has, so a loop over the table needs no version check.
ARGUMENT_DEPENDENT_REPLACEMENTS: dict[str, Callable[..., object]] = {
    "log": math_log,
    "pow": math_pow,
    "hypot": math_hypot,
    "dist": math_dist,
    "prod": math_prod,
    "fsum": math_fsum,
    "sumprod": math_sumprod,
}
if hasattr(math, "fma"):
    ARGUMENT_DEPENDENT_REPLACEMENTS["fma"] = math_fma
