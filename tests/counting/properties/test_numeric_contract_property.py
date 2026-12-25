"""Property-based tests: a CountedFloat behaves exactly like the float it wraps.

For every supported operator and operand type, `CountedFloat(x) op y` must match `x op y` in
value, result type (contagion), and error behavior. These blanket the numeric contract that the
golden corpus, the table of operations in `tests/counting/golden/corpus/`, probes point-by-point: a
point-by-point suite only reaches the operand types and values someone thought to enumerate, so a hole
in the protocol surface — a reflected operator, an operand type that silently demotes to plain float —
survives until a caller finds it.

The operators, the conversions to int and `round` are covered here; the golden corpus checks the
patched `math.*` functions.
"""

import itertools
import math
import operator
from collections.abc import Callable
from fractions import Fraction

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from counted_float import CountedFloat

# ==================================================================================================
#  Strategies
# ==================================================================================================
_floats = st.floats(allow_nan=True, allow_infinity=True, width=64)
_finite = st.floats(allow_nan=False, allow_infinity=False, width=64)

# operators whose result is a (contagious) float
_ARITHMETIC = [operator.add, operator.sub, operator.mul, operator.truediv, operator.floordiv, operator.mod]
_COMPARISONS = [operator.eq, operator.ne, operator.lt, operator.le, operator.gt, operator.ge]
# random floats rarely hit these values, and code with a shortcut for one of them can lose the result type
_SPECIAL_OPERANDS = [0.0, -0.0, 1.0, -1.0, 2.0]
_CONVERSIONS_TO_INT = [int, math.floor, math.ceil, math.trunc, round]


# ==================================================================================================
#  Helpers
# ==================================================================================================
def _outcome(op: Callable, *operands: object) -> tuple[str, object]:
    """Return `("ok", value)` or `("err", ExceptionType)` for `op(*operands)`."""
    try:
        return ("ok", op(*operands))
    except Exception as e:  # noqa: BLE001 -- deliberately capturing to compare error parity with plain float
        return ("err", type(e))


def _values_match(plain: object, counted: object) -> bool:
    """Value parity, treating NaN as equal to NaN and allowing complex / tuple (divmod) results."""
    if isinstance(plain, tuple) and isinstance(counted, tuple):
        if len(plain) != len(counted):
            return False
        else:
            return all(_values_match(p, c) for p, c in zip(plain, counted, strict=True))
    if isinstance(plain, complex) or isinstance(counted, complex):
        return plain == counted
    p, c = float(plain), float(counted)  # ty: ignore[invalid-argument-type] -- both are real numbers here
    return (math.isnan(p) and math.isnan(c)) or p == c


def _assert_parity(op: Callable, x: float, other: object) -> None:
    """`op(CountedFloat(x), other)` matches `op(x, other)` in value, type, and error."""
    _assert_outcomes_match(plain=_outcome(op, x, other), counted=_outcome(op, CountedFloat(x), other))


def _assert_outcomes_match(*, plain: tuple[str, object], counted: tuple[str, object]) -> None:
    """Assert that 2 results of `_outcome` hold the same value or the same type of error."""
    assert plain[0] == counted[0]  # both produced a value, or both raised
    if plain[0] == "err":
        assert plain[1] == counted[1]  # same exception type
    else:
        assert _values_match(plain[1], counted[1])


# ==================================================================================================
#  Arithmetic
# ==================================================================================================
@pytest.mark.parametrize("op", _ARITHMETIC)
@settings(deadline=None)
@given(x=_floats, y=_floats)
def test_arithmetic_matches_float(op: Callable, x: float, y: float) -> None:
    _assert_parity(op, x, y)
    _assert_parity(op, x, CountedFloat(y))  # both operands counted


@pytest.mark.parametrize("op", [*_ARITHMETIC, divmod, operator.pow])
@settings(deadline=None)
@given(x=_finite, y=_finite)
def test_arithmetic_with_only_the_right_operand_counted_matches_float(op: Callable, x: float, y: float) -> None:
    """With a plain left operand, a reflected operator such as `__rsub__` gives the value or error of a plain float."""
    # --- act / assert -----------------
    _assert_outcomes_match(plain=_outcome(op, x, y), counted=_outcome(op, x, CountedFloat(y)))


@pytest.mark.parametrize(("is_x_counted", "is_y_counted"), [(True, False), (False, True), (True, True)])
@pytest.mark.parametrize("op", [*_ARITHMETIC, divmod, operator.pow])
def test_arithmetic_with_special_operands_matches_float_and_stays_counted(
    op: Callable, is_x_counted: bool, is_y_counted: bool
) -> None:
    """Special operands and equal operands give the value or error of a plain float, and a `CountedFloat` as result."""
    for x, y in itertools.product(_SPECIAL_OPERANDS, repeat=2):
        # --- arrange ----------------------
        left = CountedFloat(x) if is_x_counted else x
        right = CountedFloat(y) if is_y_counted else y

        # --- act --------------------------
        kind, value = _outcome(op, left, right)

        # --- assert -----------------------
        _assert_outcomes_match(plain=_outcome(op, x, y), counted=(kind, value))
        if kind == "ok":
            # `x ** 0.0` and `1.0 ** y` don't depend on the counted operand, so they give a plain 1.0
            is_constant = op is operator.pow and ((y == 0.0 and not is_y_counted) or (x == 1.0 and not is_x_counted))
            results = value if isinstance(value, tuple) else (value,)
            assert {type(result) for result in results} == {float if is_constant else CountedFloat}, (x, y)


@pytest.mark.parametrize("op", _ARITHMETIC)
@settings(deadline=None)
@given(x=_finite, y=_finite)
def test_arithmetic_result_is_contagious(op: Callable, x: float, y: float) -> None:
    # whenever a real value is produced, it stays a CountedFloat
    kind, value = _outcome(op, CountedFloat(x), y)
    if kind == "ok":
        assert isinstance(value, CountedFloat)


@settings(deadline=None)
@given(x=_finite, y=_finite)
def test_pow_matches_float(x: float, y: float) -> None:
    # pow may produce a complex result for a negative base with a fractional exponent
    _assert_parity(operator.pow, x, y)


@settings(deadline=None)
@given(x=_floats, y=_floats)
def test_divmod_matches_float(x: float, y: float) -> None:
    _assert_parity(divmod, x, y)
    # when it produces a result, both quotient and remainder are contagious
    try:
        quotient, remainder = divmod(CountedFloat(x), y)
    except ZeroDivisionError:
        return
    assert isinstance(quotient, CountedFloat)
    assert isinstance(remainder, CountedFloat)


# ==================================================================================================
#  Comparisons
# ==================================================================================================
@pytest.mark.parametrize("y_type", [float, CountedFloat])
@pytest.mark.parametrize("op", _COMPARISONS)
@settings(deadline=None)
@given(x=_floats, y=_floats)
@example(x=1.5, y=1.5)  # this example makes sure that every run compares 2 equal values
def test_comparison_matches_float(op: Callable, y_type: type[float], x: float, y: float) -> None:
    """Comparing a counted value with a plain or a counted one gives the same bool as comparing the plain floats."""
    # --- act / assert -----------------
    result = op(CountedFloat(x), y_type(y))
    assert result == op(x, y)
    assert isinstance(result, bool)


@pytest.mark.parametrize("op", _COMPARISONS)
@settings(deadline=None)
@given(x=_floats, n=st.integers(min_value=-1000, max_value=1000))
@example(x=0.0, n=0)  # this example makes sure that every run compares 2 equal values
def test_comparison_with_int_operand_matches_float(op: Callable, x: float, n: int) -> None:
    """Comparing a counted value with an int gives the same bool as comparing the plain float with that int."""
    # --- act / assert -----------------
    assert op(CountedFloat(x), n) is op(x, n)


# ==================================================================================================
#  Unary
# ==================================================================================================
@settings(deadline=None)
@given(x=_floats)
def test_unary_operators_match_float(x: float) -> None:
    for plain, counted in [(-x, -CountedFloat(x)), (+x, +CountedFloat(x)), (abs(x), abs(CountedFloat(x)))]:
        assert _values_match(plain, counted)
        assert isinstance(counted, CountedFloat)


# ==================================================================================================
#  Hash
# ==================================================================================================
@settings(deadline=None)
@given(x=st.floats(allow_nan=False))  # the hash of a NaN depends on the object, not on its value
@example(x=0.0)
@example(x=-1.0)  # Python replaces a hash of -1 by -2, because -1 reports an error in its C code
def test_hash_matches_float(x: float) -> None:
    """A `CountedFloat` has the hash of the plain float, so both find the same entry of a dict."""
    # --- act / assert -----------------
    assert hash(CountedFloat(x)) == hash(x)


# ==================================================================================================
#  Conversion to int and rounding
# ==================================================================================================
@pytest.mark.parametrize("convert", _CONVERSIONS_TO_INT)
@settings(deadline=None)
@given(x=_floats)
@example(x=2.7)  # 2.7 and -2.7 together tell all conversions apart, except int and trunc, which always agree
@example(x=-2.7)
def test_conversion_to_int_matches_float(convert: Callable, x: float) -> None:
    """Each conversion gives the same int as for the plain float, or raises the same error for infinity and NaN."""
    # --- act / assert -----------------
    kind, value = _outcome(convert, CountedFloat(x))
    assert (kind, value) == _outcome(convert, x)
    if kind == "ok":
        assert type(value) is int


@settings(deadline=None)
@given(x=_floats, n_digits=st.integers(min_value=-5, max_value=5))
def test_round_to_digits_matches_float(x: float, n_digits: int) -> None:
    """Rounding to a number of digits gives the same value as for the plain float, as a `CountedFloat`."""
    # --- act / assert -----------------
    result = round(CountedFloat(x), n_digits)
    assert _values_match(round(x, n_digits), result)
    assert isinstance(result, CountedFloat)


# ==================================================================================================
#  Foreign / mixed operand types
# ==================================================================================================
@pytest.mark.parametrize("op", [*_ARITHMETIC, operator.pow])
@settings(deadline=None)
@given(x=_finite, n=st.integers(min_value=-1000, max_value=1000))
def test_arithmetic_with_int_operand_matches_float(op: Callable, x: float, n: int) -> None:
    _assert_parity(op, x, n)


@pytest.mark.parametrize("op", _ARITHMETIC)
@settings(deadline=None)
@given(x=_finite, frac=st.fractions())
def test_arithmetic_with_fraction_operand_matches_float(op: Callable, x: float, frac: Fraction) -> None:
    _assert_parity(op, x, frac)
