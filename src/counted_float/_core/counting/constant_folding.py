"""Each function in this module counts the flops of 1 kind of operation with a constant operand.

A constant is any operand that is not a `CountedFloat`. The cost model prices Python code as an imaginary
C translation of it, the compiled port.

The compiled port knows the value of a constant at build time, so it can often use a cheaper operation, or
none at all: `x ** 2` becomes `x * x`, which counts MUL and not POW.

The rules are in docs/cost_model_rules.md. A citation such as "rule 1 - identity-folds-are-sign-exact" names
a rule from that page and an entry of docs/cost_model_interpretations.md.

A call such as `cnt.note("const base 2 -> exp2")` sets the explanation that `Verbosity.INFO` prints with the
next flop. At the other levels, it does nothing.
"""

from __future__ import annotations

from math import frexp as _frexp  # a FlopCountingContext can replace math.frexp, so this keeps the original
from typing import TYPE_CHECKING

from .thread_counter import _TLS, _create_thread_state

if TYPE_CHECKING:
    from .thread_counter import CountsTarget


def count_pow_with_constant_exponent(exponent: float) -> None:
    """Count the flops of `x ** exponent` with a constant exponent.

    Only the value of the exponent matters, so 2 and 2.0 count the same.

    - 0: nothing, because IEEE 754 and C99 define `pow(x, 0)` as 1.0 for every x, NaN and infinity included.
      The compiled port contains only the constant 1.0.
    - 1: nothing, because the result is x itself
    - 0.5: SQRT
    - -0.5: SQRT + DIV
    - -1: DIV
    - any other whole number from -16 to 16: the MULs of a square-and-multiply chain, such as 2 MUL for
      `x ** 3` and 3 MUL for `x ** 8`, plus DIV if the exponent is negative. The entry exponent-chain-bound of
      docs/cost_model_interpretations.md explains why the range ends at 16.
    - anything else: POW
    """
    value = float(exponent)
    if value in (0.0, 1.0):
        return
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    if value == 0.5:
        cnt.note("const exponent 0.5 -> sqrt")
        cnt.SQRT += 1
        return
    if value == -0.5:
        cnt.note("const exponent -0.5 -> sqrt + reciprocal")
        cnt.SQRT += 1
        cnt.DIV += 1
        return
    if value == -1.0:
        cnt.note("const exponent -1 -> reciprocal")
        cnt.DIV += 1
        return
    if value.is_integer() and 2 <= abs(value) <= 16:
        n = abs(int(value))
        # This is 1 squaring for each binary digit of n after the first, and 1 more multiplication for each of
        # these digits that is 1.
        n_muls = (n.bit_length() - 1) + bin(n).count("1") - 1
        # every text passed to `note` is a constant string: `note` is also called when nothing is
        # logged, so formatting a text here would slow down those runs too
        cnt.note("const exponent -> square-and-multiply")
        cnt.MUL += n_muls
        if value < 0:
            cnt.note("negative exponent -> reciprocal")
            cnt.DIV += 1
        return
    cnt.POW += 1


def count_div_with_constant_divisor(divisor: float) -> None:
    """Count the flops of `x / divisor` with a constant divisor.

    Only the value of the divisor matters, so 2 and 2.0 count the same.

    - 1: nothing, because the result is x itself
    - -1: MINUS, because `x / -1.0` is exactly `-x`
    - any other power of 2, positive or negative, whose reciprocal is finite: MUL, because `x * (1/divisor)`
      is exactly `x / divisor`
    - anything else: DIV
    """
    if divisor == 1.0:
        return
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    if divisor == -1.0:
        # This test comes before the test for the powers of 2, because -1.0 is one of them and would count MUL
        # (rule 1 - identity-folds-are-sign-exact).
        cnt.note("constant divisor -1.0 -> sign flip")
        cnt.MINUS += 1
        return
    mantissa, exponent = _frexp(divisor)
    # A power of 2 has a mantissa of exactly 0.5 or -0.5, and equals 2**(exponent-1) apart from its sign. Its
    # reciprocal 2**(1-exponent) is finite only for an exponent of -1022 or more; below that, the
    # multiplication would give another result (rule 1 - reciprocal-exactness-bound).
    if mantissa in (0.5, -0.5) and exponent >= -1022:
        cnt.note("power-of-two constant divisor -> reciprocal multiply")
        cnt.MUL += 1
    else:
        cnt.DIV += 1


def count_mul_with_identity_multiplier(multiplier: float) -> None:
    """Count the flops of `x * multiplier` with a constant multiplier of 1.0 or -1.0.

    Multiplying by 1.0 counts nothing, because the compiled port emits no instruction for it. Multiplying by
    -1.0 counts MINUS, because it only changes the sign (rule 1 - identity-folds-are-sign-exact).

    The caller must check that the multiplier is 1.0 or -1.0, because any other value would count MINUS too. A
    check in this function would add a function call to every multiplication by another constant.
    """
    if multiplier == 1.0:
        return
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    cnt.note("constant multiplier -1.0 -> sign flip")
    cnt.MINUS += 1


def count_mod_with_constant_divisor(divisor: float) -> None:
    """Count the flops of `x % divisor` with a constant divisor.

    `divmod(x, divisor)` counts the same flops, because computing the remainder
    `x - divisor * floor(x / divisor)` already computes the quotient.

    The constant can make only 2 of the 4 operations cheaper, because the other 2 don't use it:

    - The division counts as in `x / divisor` (rule 1 - reciprocal-exactness-bound).
    - The multiplication counts MUL, because the floor is only known at runtime. But the multiplication counts
      nothing for a divisor of 1.0, and MINUS for a divisor of -1.0 (rule 1 - identity-folds-are-sign-exact).
    - The floor counts RND, and the subtraction counts SUB.
    """
    # At Verbosity.INFO, each increment prints a line, so the order of the increments is visible to
    # users. `CountedFloat.__mod__` and `CountedFloat.__divmod__` use the same order for a counted divisor.
    count_div_with_constant_divisor(divisor)
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    if divisor == 1.0 or divisor == -1.0:
        count_mul_with_identity_multiplier(divisor)
    else:
        cnt.MUL += 1
    cnt.RND += 1
    cnt.SUB += 1


def count_pow_with_constant_base(base: float) -> None:
    """Count the flops of `base ** x` with a constant base.

    Only the value of the base matters, so 2 and 2.0 count the same.

    - 2: EXP2
    - 10: EXP10
    - anything else: POW

    The callers never pass a base of 1. IEEE 754 and C99 define `pow(1, x)` as 1.0 for every x, NaN included,
    so the callers return that constant as a plain float and count nothing.
    """
    value = float(base)
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    if value == 2.0:
        cnt.note("const base 2 -> exp2")
        cnt.EXP2 += 1
    elif value == 10.0:
        cnt.note("const base 10 -> exp10")
        cnt.EXP10 += 1
    else:
        cnt.POW += 1
