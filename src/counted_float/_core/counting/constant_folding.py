"""Each function in this module counts the flops of 1 kind of operation with a constant operand.

A constant is any operand that is not a `CountedFloat`. The compiled port knows its value at build time,
so a cheaper operation may do, or none at all: `x ** 2` becomes `x * x`, which counts MUL and not POW.
docs/cost_model_rules.md and docs/cost_model_interpretations.md hold the rules.

`**` and `math.pow` call the same functions, so both count the same.
"""

from __future__ import annotations

from math import frexp as _frexp  # the raw builtin: contexts that report uncounted operations patch math.frexp
from typing import TYPE_CHECKING

from .thread_counter import _TLS, _create_thread_state

if TYPE_CHECKING:
    from .thread_counter import CountsTarget


def count_pow_with_constant_exponent(exponent: float) -> None:
    """Register the flops a compiled port would execute for `x ** exponent` with a constant exponent.

    Constants are folded by value (an int and an equal-valued plain float compile identically):
      - 0                        -> nothing (IEEE 754 and C99 define pow(x, 0) as 1.0 for every
                                    x, nan and infinities included, so the port ships the
                                    constant — __pow__ returns it plain)
      - 1                        -> nothing (the expression folds away to x itself, still counted)
      - 0.5 / -0.5               -> SQRT / SQRT + DIV
      - -1                       -> DIV (reciprocal)
      - integer 2 <= |n| <= 16   -> square-and-multiply MULs (x**3 -> 2 MUL, x**8 -> 3 MUL, ...),
                                    plus one DIV when negative; the |n| <= 16 cutoff keeps the
                                    model honest — beyond it real compilers' powi expansion
                                    varies and a generic POW is a fair stand-in. The chain is a
                                    source-level porting decision, priced as written — not a
                                    toolchain transformation needing bit-identity to libm pow;
                                    see exponent-chain-bound in docs/cost_model_interpretations.md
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
        # a constant string, like every rationale: the counting sites hand one over on every call,
        # so building one costs even the runs that never render it
        cnt.note("const exponent -> square-and-multiply")
        cnt.MUL += n_muls
        if value < 0:
            cnt.note("negative exponent -> reciprocal")
            cnt.DIV += 1
        return
    cnt.POW += 1


def count_div_with_constant_divisor(divisor: float) -> None:
    """Register the flops a compiled port would execute for `x / divisor` with a constant divisor.

    Constants are folded by value (an int and an equal-valued plain float compile identically):
    a divisor of 1 counts nothing (`x / 1.0` folds away entirely — a compiled port emits no
    instruction, mirroring `x ** 1`), and any other power-of-two divisor of either sign with a
    finite reciprocal counts MUL — for exactly those divisors `x * (1/c)` is bit-identical to
    `x / c`, so a standard-C compiler applies the reciprocal fold at plain `-O2`. Every
    other divisor counts DIV.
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

    The identity folds of rule 1 - identity-folds-are-sign-exact: multiplying by constant 1 folds away
    entirely (a compiled port emits no instruction), multiplying by constant -1 reduces to a bare
    sign flip and counts MINUS. Callers pre-check the multiplier, so any other value is a bug.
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
    """Register the flops a compiled port would execute for `x % divisor` with a constant divisor.

    `divmod(x, divisor)` counts the same flops, because its quotient is a step of the remainder
    `x - divisor*floor(x/divisor)`. The constant takes part in 2 of the 4 operations:
      - the division folds as in a bare `/` (rule 1 - reciprocal-exactness-bound);
      - the multiplication folds only for a divisor of 1.0, which counts nothing, or -1.0, which counts
        MINUS (rule 1 - identity-folds-are-sign-exact). For any other divisor it counts MUL, because the
        floor is only known at runtime;
      - the floor and the subtraction always count RND and SUB.

    Args:
        cnt: The calling thread's `_TLS.flop_counts`. Another object would get only part of the flops,
            because the functions called here for the division and for a divisor of 1.0 or -1.0 look up
            the thread's object themselves.
        divisor: The constant divisor.
    """
    # At Verbosity.INFO, each increment prints a line, so the order of the increments is visible to
    # users. `%` and `divmod` use the same order for a counted divisor.
    count_div_with_constant_divisor(divisor)
    if divisor == 1.0 or divisor == -1.0:
        count_mul_with_identity_multiplier(divisor)
    else:
        cnt.MUL += 1
    cnt.RND += 1
    cnt.SUB += 1


def count_pow_with_constant_base(base: float) -> None:
    """Register the flops a compiled port would execute for `base ** x` with a constant base.

    Constants are folded by value: base 2 -> EXP2, base 10 -> EXP10, anything else -> POW.

    Base 1 never arrives here: IEEE 754 and C99 make pow(1, y) 1.0 for every y (nan included),
    so the callers return that constant as a plain float without counting, the way __pow__
    handles a constant exponent of 0.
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
