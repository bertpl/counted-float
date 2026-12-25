"""This module times 1 operation of each flop type, with and without counting.

Each flop type has a loop that applies 1 operation to all elements of a pool, which is a list of input values.
The loop is timed on 2 pools: 1 of plain floats, and 1 in which an operand of each operation is a
`CountedFloat`. For I2F, the pools hold ints, and the constructor `float` or `CountedFloat`.

The overhead is the ratio of the 2 times. Both include the time of the loop itself, as in real Python code, so
the ratio is lower than that of the operations alone.

The counted loops run inside a `FlopCountingContext`, because `math` functions only count while a context is
open. Operators would count without one, but users run them in a context too.

The input values avoid the constants for which a cheaper flop type is counted, such as a divisor of 2. The
only exception is EXP10, which is only counted for a constant base of 10, as in `10.0 ** x`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from counted_float._core.counting import CountedFloat, FlopCountingContext
from counted_float._core.micro_benchmarking import MicroBenchmark
from counted_float._core.models import FlopType

if TYPE_CHECKING:
    from collections.abc import Callable

# The elements of a pool differ per loop: a number, a tuple of numbers, 2 points, or a constructor with an
# int.
_Pool = list[Any]


# ==================================================================================================
#  Pools
# ==================================================================================================
_POOL_SIZE = 256


def _spread(lo: float, hi: float) -> list[float]:
    """Return `_POOL_SIZE` evenly spaced values between the limits, without the limits themselves.

    The values are the same in every run.
    """
    width = hi - lo
    return [lo + width * (2 * i + 1) / (2 * _POOL_SIZE) for i in range(_POOL_SIZE)]


def _wrapped(values: list[float], counted: bool) -> _Pool:
    """Return the values as `CountedFloat` values if `counted` is True, and otherwise as plain floats."""
    if counted:
        return [CountedFloat(v) for v in values]
    else:
        return list(values)


def _unary_pool(lo: float, hi: float) -> Callable[[bool], _Pool]:
    """Return a function that creates a pool of numbers between the limits."""

    def make(counted: bool) -> _Pool:
        return _wrapped(_spread(lo, hi), counted)

    return make


def _pair_pool(lo: float, hi: float) -> Callable[[bool], _Pool]:
    """Return a function that creates a pool of pairs (x, y), in which only x can be a `CountedFloat`."""

    def make(counted: bool) -> _Pool:
        xs = _wrapped(_spread(lo, hi), counted)
        ys = _spread(lo + 0.05, hi - 0.05)
        return list(zip(xs, ys, strict=True))

    return make


def _triple_pool(lo: float, hi: float) -> Callable[[bool], _Pool]:
    """Return a function that creates a pool of triples (x, y, z), in which only x can be a `CountedFloat`."""

    def make(counted: bool) -> _Pool:
        xs = _wrapped(_spread(lo, hi), counted)
        ys = _spread(lo + 0.05, hi - 0.05)
        zs = _spread(lo + 0.11, hi - 0.11)
        return list(zip(xs, ys, zs, strict=True))

    return make


def _point_pair_pool(lo: float, hi: float) -> Callable[[bool], _Pool]:
    """Return a function that creates a pool of pairs of 2-dimensional points.

    Only the first coordinate of the first point can be a `CountedFloat`.
    """

    def make(counted: bool) -> _Pool:
        xs = _wrapped(_spread(lo, hi), counted)
        x2s = _spread(lo + 0.03, hi - 0.03)
        y1s = _spread(lo + 0.07, hi - 0.07)
        y2s = _spread(lo + 0.13, hi - 0.13)
        return [((x, x2), (y1, y2)) for x, x2, y1, y2 in zip(xs, x2s, y1s, y2s, strict=True)]

    return make


def _int_constructor_pool() -> Callable[[bool], _Pool]:
    """Return a function that creates a pool of pairs (constructor, int).

    I2F is counted when a `CountedFloat` is created from an int, so this pool compares `CountedFloat(i)` with
    `float(i)`. The constructor is part of the pool, so that both variants run the same loop.
    """

    def make(counted: bool) -> _Pool:
        constructor = CountedFloat if counted else float
        return [(constructor, 3 + 5 * i) for i in range(_POOL_SIZE)]

    return make


# ==================================================================================================
#  Loops
# ==================================================================================================
# Each flop type has a loop function of its own. A shared loop would have to call the operation as a function,
# and the time of that call would be part of the result.
def _loop_abs(pool: _Pool) -> None:
    """Compute `abs(x)` for each element of the pool."""
    for x in pool:
        _ = abs(x)


def _loop_minus(pool: _Pool) -> None:
    """Compute `-x` for each element of the pool."""
    for x in pool:
        _ = -x


def _loop_copysign(pool: _Pool) -> None:
    """Compute `math.copysign(x, y)` for each element of the pool."""
    for x, y in pool:
        _ = math.copysign(x, y)


def _loop_comp(pool: _Pool) -> None:
    """Compute `x <= y` for each element of the pool."""
    for x, y in pool:
        _ = x <= y


def _loop_rnd(pool: _Pool) -> None:
    """Compute `round(x, 0)` for each element of the pool."""
    for x in pool:
        _ = round(x, 0)


def _loop_f2i(pool: _Pool) -> None:
    """Compute `int(x)` for each element of the pool."""
    for x in pool:
        _ = int(x)


def _loop_i2f(pool: _Pool) -> None:
    """Call the constructor on the int, for each element of the pool."""
    for constructor, i in pool:
        _ = constructor(i)


def _loop_add(pool: _Pool) -> None:
    """Compute `x + y` for each element of the pool."""
    for x, y in pool:
        _ = x + y


def _loop_sub(pool: _Pool) -> None:
    """Compute `x - y` for each element of the pool."""
    for x, y in pool:
        _ = x - y


def _loop_mul(pool: _Pool) -> None:
    """Compute `x * y` for each element of the pool."""
    for x, y in pool:
        _ = x * y


def _loop_div(pool: _Pool) -> None:
    """Compute `x / y` for each element of the pool."""
    for x, y in pool:
        _ = x / y


def _loop_fma(pool: _Pool) -> None:
    """Compute `math.fma(x, y, z)` for each element of the pool."""
    for x, y, z in pool:
        _ = math.fma(x, y, z)  # ty: ignore[missing-attribute] -- registered only where math.fma exists (3.13+)


def _loop_sqrt(pool: _Pool) -> None:
    """Compute `math.sqrt(x)` for each element of the pool."""
    for x in pool:
        _ = math.sqrt(x)


def _loop_cbrt(pool: _Pool) -> None:
    """Compute `math.cbrt(x)` for each element of the pool."""
    for x in pool:
        _ = math.cbrt(x)


def _loop_exp(pool: _Pool) -> None:
    """Compute `math.exp(x)` for each element of the pool."""
    for x in pool:
        _ = math.exp(x)


def _loop_exp2(pool: _Pool) -> None:
    """Compute `math.exp2(x)` for each element of the pool."""
    for x in pool:
        _ = math.exp2(x)


def _loop_exp10(pool: _Pool) -> None:
    """Compute `10.0 ** x` for each element of the pool."""
    for x in pool:
        _ = 10.0**x


def _loop_log(pool: _Pool) -> None:
    """Compute `math.log(x)` for each element of the pool."""
    for x in pool:
        _ = math.log(x)


def _loop_log2(pool: _Pool) -> None:
    """Compute `math.log2(x)` for each element of the pool."""
    for x in pool:
        _ = math.log2(x)


def _loop_log10(pool: _Pool) -> None:
    """Compute `math.log10(x)` for each element of the pool."""
    for x in pool:
        _ = math.log10(x)


def _loop_pow(pool: _Pool) -> None:
    """Compute `x ** y` for each element of the pool."""
    for x, y in pool:
        _ = x**y


def _loop_sin(pool: _Pool) -> None:
    """Compute `math.sin(x)` for each element of the pool."""
    for x in pool:
        _ = math.sin(x)


def _loop_cos(pool: _Pool) -> None:
    """Compute `math.cos(x)` for each element of the pool."""
    for x in pool:
        _ = math.cos(x)


def _loop_tan(pool: _Pool) -> None:
    """Compute `math.tan(x)` for each element of the pool."""
    for x in pool:
        _ = math.tan(x)


def _loop_asin(pool: _Pool) -> None:
    """Compute `math.asin(x)` for each element of the pool."""
    for x in pool:
        _ = math.asin(x)


def _loop_acos(pool: _Pool) -> None:
    """Compute `math.acos(x)` for each element of the pool."""
    for x in pool:
        _ = math.acos(x)


def _loop_atan(pool: _Pool) -> None:
    """Compute `math.atan(x)` for each element of the pool."""
    for x in pool:
        _ = math.atan(x)


def _loop_atan2(pool: _Pool) -> None:
    """Compute `math.atan2(x, y)` for each element of the pool."""
    for x, y in pool:
        _ = math.atan2(x, y)


def _loop_hypot(pool: _Pool) -> None:
    """Compute `math.hypot(x, y)` for each element of the pool."""
    for x, y in pool:
        _ = math.hypot(x, y)


def _loop_expm1(pool: _Pool) -> None:
    """Compute `math.expm1(x)` for each element of the pool."""
    for x in pool:
        _ = math.expm1(x)


def _loop_log1p(pool: _Pool) -> None:
    """Compute `math.log1p(x)` for each element of the pool."""
    for x in pool:
        _ = math.log1p(x)


def _loop_fmod(pool: _Pool) -> None:
    """Compute `math.fmod(x, y)` for each element of the pool."""
    for x, y in pool:
        _ = math.fmod(x, y)


def _loop_remainder(pool: _Pool) -> None:
    """Compute `math.remainder(x, y)` for each element of the pool."""
    for x, y in pool:
        _ = math.remainder(x, y)


def _loop_sinh(pool: _Pool) -> None:
    """Compute `math.sinh(x)` for each element of the pool."""
    for x in pool:
        _ = math.sinh(x)


def _loop_cosh(pool: _Pool) -> None:
    """Compute `math.cosh(x)` for each element of the pool."""
    for x in pool:
        _ = math.cosh(x)


def _loop_tanh(pool: _Pool) -> None:
    """Compute `math.tanh(x)` for each element of the pool."""
    for x in pool:
        _ = math.tanh(x)


def _loop_asinh(pool: _Pool) -> None:
    """Compute `math.asinh(x)` for each element of the pool."""
    for x in pool:
        _ = math.asinh(x)


def _loop_acosh(pool: _Pool) -> None:
    """Compute `math.acosh(x)` for each element of the pool."""
    for x in pool:
        _ = math.acosh(x)


def _loop_atanh(pool: _Pool) -> None:
    """Compute `math.atanh(x)` for each element of the pool."""
    for x in pool:
        _ = math.atanh(x)


def _loop_dist(pool: _Pool) -> None:
    """Compute `math.dist(p, q)` for each element of the pool."""
    for p, q in pool:
        _ = math.dist(p, q)


def _loop_sumprod(pool: _Pool) -> None:
    """Compute `math.sumprod(p, q)` for each element of the pool."""
    for p, q in pool:
        _ = math.sumprod(p, q)  # ty: ignore[missing-attribute] -- registered only where math.sumprod exists (3.12+)


def _loop_gamma(pool: _Pool) -> None:
    """Compute `math.gamma(x)` for each element of the pool."""
    for x in pool:
        _ = math.gamma(x)


def _loop_lgamma(pool: _Pool) -> None:
    """Compute `math.lgamma(x)` for each element of the pool."""
    for x in pool:
        _ = math.lgamma(x)


def _loop_erf(pool: _Pool) -> None:
    """Compute `math.erf(x)` for each element of the pool."""
    for x in pool:
        _ = math.erf(x)


def _loop_erfc(pool: _Pool) -> None:
    """Compute `math.erfc(x)` for each element of the pool."""
    for x in pool:
        _ = math.erfc(x)


# ==================================================================================================
#  Table of the loops
# ==================================================================================================
@dataclass(frozen=True)
class FlopTypeLoopSpec:
    """A spec tells how the overhead of 1 flop type is measured.

    Attributes:
        flop_type: The flop type.
        expression: The operation in the loop, for printing.
        loop: The loop to time, which receives a pool.
        make_pool: The function that creates the pool. Its argument tells whether to use `CountedFloat`
            values.
    """

    flop_type: FlopType
    expression: str
    loop: Callable[[_Pool], None]
    make_pool: Callable[[bool], _Pool]


def _all_loop_specs() -> list[FlopTypeLoopSpec]:
    """Return a spec for each flop type that has a loop, in the order of `FlopType`.

    The list includes flop types that this Python version can't measure; `per_flop_type_specs` leaves them
    out.
    """
    generic = (1.1, 2.9)  # most functions accept these values, and none of them is 0, 1 or 2
    open_unit = (-0.9, 0.9)  # asin, acos and atanh need values between -1 and 1
    return [
        FlopTypeLoopSpec(FlopType.ABS, "abs(x)", _loop_abs, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.MINUS, "-x", _loop_minus, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.COPYSIGN, "math.copysign(x, y)", _loop_copysign, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.COMP, "x <= y", _loop_comp, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.RND, "round(x, 0)", _loop_rnd, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.F2I, "int(x)", _loop_f2i, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.I2F, "CountedFloat(i) vs float(i)", _loop_i2f, _int_constructor_pool()),
        FlopTypeLoopSpec(FlopType.ADD, "x + y", _loop_add, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.SUB, "x - y", _loop_sub, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.MUL, "x * y", _loop_mul, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.DIV, "x / y", _loop_div, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.FMA, "math.fma(x, y, z)", _loop_fma, _triple_pool(*generic)),
        FlopTypeLoopSpec(FlopType.SQRT, "math.sqrt(x)", _loop_sqrt, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.CBRT, "math.cbrt(x)", _loop_cbrt, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.EXP, "math.exp(x)", _loop_exp, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.EXP2, "math.exp2(x)", _loop_exp2, _unary_pool(*generic)),
        # `math` has no function of its own for EXP10, so this loop uses the operator with a constant base
        FlopTypeLoopSpec(FlopType.EXP10, "10.0 ** x", _loop_exp10, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.LOG, "math.log(x)", _loop_log, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.LOG2, "math.log2(x)", _loop_log2, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.LOG10, "math.log10(x)", _loop_log10, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.POW, "x ** y", _loop_pow, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.SIN, "math.sin(x)", _loop_sin, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.COS, "math.cos(x)", _loop_cos, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.TAN, "math.tan(x)", _loop_tan, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.ASIN, "math.asin(x)", _loop_asin, _unary_pool(*open_unit)),
        FlopTypeLoopSpec(FlopType.ACOS, "math.acos(x)", _loop_acos, _unary_pool(*open_unit)),
        FlopTypeLoopSpec(FlopType.ATAN, "math.atan(x)", _loop_atan, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.ATAN2, "math.atan2(x, y)", _loop_atan2, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.HYPOT, "math.hypot(x, y)", _loop_hypot, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.EXPM1, "math.expm1(x)", _loop_expm1, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.LOG1P, "math.log1p(x)", _loop_log1p, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.FMOD, "math.fmod(x, y)", _loop_fmod, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.REMAINDER, "math.remainder(x, y)", _loop_remainder, _pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.SINH, "math.sinh(x)", _loop_sinh, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.COSH, "math.cosh(x)", _loop_cosh, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.TANH, "math.tanh(x)", _loop_tanh, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.ASINH, "math.asinh(x)", _loop_asinh, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.ACOSH, "math.acosh(x)", _loop_acosh, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.ATANH, "math.atanh(x)", _loop_atanh, _unary_pool(*open_unit)),
        FlopTypeLoopSpec(FlopType.DIST, "math.dist(p, q)", _loop_dist, _point_pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.SUMPROD, "math.sumprod(p, q)", _loop_sumprod, _point_pair_pool(*generic)),
        FlopTypeLoopSpec(FlopType.GAMMA, "math.gamma(x)", _loop_gamma, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.LGAMMA, "math.lgamma(x)", _loop_lgamma, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.ERF, "math.erf(x)", _loop_erf, _unary_pool(*generic)),
        FlopTypeLoopSpec(FlopType.ERFC, "math.erfc(x)", _loop_erfc, _unary_pool(*generic)),
    ]


def _runtime_unavailable() -> dict[FlopType, str]:
    """Return the flop types whose `math` function this Python version lacks, each with the reason."""
    unavailable: dict[FlopType, str] = {}
    if not hasattr(math, "fma"):
        unavailable[FlopType.FMA] = "math.fma is unavailable on this Python (added in 3.13)"
    if not hasattr(math, "sumprod"):
        unavailable[FlopType.SUMPROD] = "math.sumprod is unavailable on this Python (added in 3.12)"
    return unavailable


def excluded_flop_types() -> dict[FlopType, str]:
    """Return the flop types that are not measured, each with the reason.

    A flop type is only excluded when it can't be measured, never because its overhead is high.
    """
    return {
        FlopType.HYPOT_XARG: "cost increment per hypot() argument beyond two; not a standalone operation",
        FlopType.DIST_XARG: "cost increment per dist() dimension beyond two; not a standalone operation",
        FlopType.SUMPROD_XELEM: "cost increment per sumprod() element beyond two; not a standalone operation",
        **_runtime_unavailable(),
    }


def per_flop_type_specs() -> list[FlopTypeLoopSpec]:
    """Return a spec for each flop type that can be measured, in the order of `FlopType`.

    This is a function and not a constant, so that the list is created while a test runs. Mutation testing
    only links code to the tests that run it, and would miss code that runs at import.
    """
    excluded = excluded_flop_types()
    return [spec for spec in _all_loop_specs() if spec.flop_type not in excluded]


# ==================================================================================================
#  PerFlopTypeLoop
# ==================================================================================================
class PerFlopTypeLoop(MicroBenchmark):
    """This benchmark times the loop of 1 flop type.

    One execution is 1 pass over the pool. The `FlopCountingContext` is opened inside the timed code. Opening
    it takes little time compared with a run.
    """

    def __init__(self, name: str, loop: Callable[[_Pool], None], pool: _Pool, in_counting_context: bool) -> None:
        """Create the benchmark.

        Args:
            name: Name of the benchmark, for printing.
            loop: The loop to time.
            pool: The input values, which the loop receives.
            in_counting_context: Whether to run inside a `FlopCountingContext`. A pool of `CountedFloat`
                values needs this.
        """
        super().__init__(name=name, single_execution="pass")
        self._loop = loop
        self._pool = pool
        self._in_counting_context = in_counting_context

    def _run_benchmark(self, n_executions: int) -> None:
        """Pass over the pool `n_executions` times."""
        if self._in_counting_context:
            with FlopCountingContext():
                for _ in range(n_executions):
                    self._loop(self._pool)
        else:
            for _ in range(n_executions):
                self._loop(self._pool)
