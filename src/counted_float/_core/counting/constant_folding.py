"""Each function in this module counts the flops of 1 kind of operation with a constant operand.

A constant is any operand that is not a `CountedFloat`. The cost model prices Python code as an imaginary
C translation of it, the compiled port.

The compiled port knows the value of a constant at build time, so it can often use a cheaper operation, or
none at all: `x ** 2` becomes `x * x`, which counts MUL and not POW.

The rules are in docs/cost_model_rules.md. A citation such as "rule 1 - identity-folds-are-sign-exact" names
a rule from that page and an entry of docs/cost_model_interpretations.md.
"""

from __future__ import annotations

from math import frexp as _frexp  # the raw builtin: contexts that report uncounted operations patch math.frexp
from typing import TYPE_CHECKING

from .thread_counter import _TLS, _create_thread_state

if TYPE_CHECKING:
    from .thread_counter import CountsTarget


def count_pow_with_constant_exponent(exponent: float) -> None:
    """Register the flops that a compiled port would execute for `x ** exponent` with a constant exponent.

    Constants are folded by value (an int and an equal-valued plain float compile identically):
      - 0                        -> nothing (IEEE 754 and C99 define pow(x, 0) as 1.0 for every
                                    x, nan and infinities included, so the port contains
                                    only the constant 1.0)
      - 1                        -> nothing (the expression folds away to x itself, still a CountedFloat)
      - 0.5 / -0.5               -> SQRT / SQRT + DIV
      - -1                       -> DIV (reciprocal)
      - integer 2 <= |n| <= 16   -> square-and-multiply MULs (x**3 -> 2 MUL, x**8 -> 3 MUL, ...),
                                    plus one DIV when negative; the entry exponent-chain-bound of
                                    docs/cost_model_interpretations.md explains why |n| stops at 16
      - anything else            -> POW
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
        n_muls = (n.bit_length() - 1) + bin(n).count("1") - 1  # square-and-multiply cost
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
    """Register the flops that a compiled port would execute for `x / divisor` with a constant divisor.

    Constants are folded by value (an int and an equal-valued plain float compile identically):
      - 1                                         -> nothing (`x / 1.0` folds away to x itself)
      - -1                                        -> MINUS (`x / -1.0` is exactly `-x`)
      - other power of two, reciprocal is finite  -> MUL (`x * (1/divisor)` is bit-identical to `x / divisor`)
      - anything else                             -> DIV
    """
    if divisor == 1.0:
        return
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    if divisor == -1.0:
        # x / -1.0 is exactly -x, so the port emits a bare sign flip — the reciprocal-multiply
        # branch below would otherwise price it as MUL (rule 1 - identity-folds-are-sign-exact)
        cnt.note("constant divisor -1.0 -> sign flip")
        cnt.MINUS += 1
        return
    mantissa, exponent = _frexp(divisor)
    # power of two iff the mantissa is exactly +/-0.5; the divisor is then 2**(exponent-1), whose
    # reciprocal 2**(1-exponent) stays finite iff exponent >= -1022 (below that it overflows and
    # the fold would not be value-preserving)
    if mantissa in (0.5, -0.5) and exponent >= -1022:
        cnt.note("power-of-two constant divisor -> reciprocal multiply")
        cnt.MUL += 1
    else:
        cnt.DIV += 1


def count_mul_with_identity_multiplier(multiplier: float) -> None:
    """Register the flops for `x * multiplier` where the constant is `1.0` or `-1.0`.

    Multiplying by constant 1 counts nothing, because a compiled port emits no instruction for it.
    Multiplying by constant -1 counts MINUS, because it only flips the sign
    (rule 1 - identity-folds-are-sign-exact). Callers pre-check the multiplier, so any other value is a bug.
    """
    if multiplier == 1.0:
        return
    try:
        cnt: CountsTarget = _TLS.flop_counts
    except AttributeError:  # first counted op on this thread
        cnt: CountsTarget = _create_thread_state()
    cnt.note("constant multiplier -1.0 -> sign flip")
    cnt.MINUS += 1


def count_mod_with_constant_divisor(cnt: CountsTarget, divisor: float) -> None:
    """Register the flops that a compiled port would execute for `x % divisor` with a constant divisor.

    `divmod(x, divisor)` counts the same flops, because computing the remainder
    `x - divisor*floor(x/divisor)` already computes the quotient `floor(x/divisor)`.

    The constant takes part in the division and the multiplication, so only those 2 can fold to something
    cheaper:
      - the division folds as in a bare `/` (rule 1 - reciprocal-exactness-bound);
      - the multiplication counts MUL, because the floor is only known at runtime. Only a divisor of 1.0
        or -1.0 folds the multiplication: 1.0 counts nothing, and -1.0 counts MINUS
        (rule 1 - identity-folds-are-sign-exact);
      - the floor and the subtraction don't involve the constant, so they always count RND and SUB.

    Args:
        cnt: The calling thread's `_TLS.flop_counts`, which the callers have already looked up. Don't pass
            another object: `count_div_with_constant_divisor` and `count_mul_with_identity_multiplier`
            always count on `_TLS.flop_counts`, so the other object would miss their flops.
        divisor: The constant divisor.
    """
    # At Verbosity.INFO, each increment prints a line, so the order of the increments is visible to
    # users. `CountedFloat.__mod__` and `CountedFloat.__divmod__` use the same order for a counted divisor.
    count_div_with_constant_divisor(divisor)
    if divisor == 1.0 or divisor == -1.0:
        count_mul_with_identity_multiplier(divisor)
    else:
        cnt.MUL += 1
    cnt.RND += 1
    cnt.SUB += 1


def count_pow_with_constant_base(base: float) -> None:
    """Register the flops that a compiled port would execute for `base ** x` with a constant base.

    Constants are folded by value:
      - 2              -> EXP2
      - 10             -> EXP10
      - anything else  -> POW

    Callers never pass base 1: IEEE 754 and C99 make pow(1, y) 1.0 for every y (nan included),
    so the callers return that constant as a plain float without counting.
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
