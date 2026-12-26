"""Interop with numpy: operators count with `np.float64` on either side, and raise a TypeError for other numpy operands.

numpy counting is an explicit non-goal. CountedFloat refuses numpy's ufunc protocol
(`__array_ufunc__ = None`), so numpy's operators return NotImplemented and Python falls back to
CountedFloat's reflected methods: `np.float64` — a plain C double subclassing `float` — counts
correctly regardless of which side it sits on.

In an operator, ndarrays and numpy scalar dtypes that do not subclass `float` raise `TypeError`,
because an uncounted result would go unnoticed.
`math.prod` and `math.sumprod` refuse an ndarray for the same reason. They do accept numpy
scalars: they count a real result, and return any other result uncounted.
"""

import math
import operator
from collections.abc import Callable

import pytest

from counted_float import CountedFloat, FlopCountingContext

np = pytest.importorskip("numpy", reason="this module tests numpy interop specifically")

_ARITHMETIC_OPS = [
    (operator.add, "ADD"),
    (operator.sub, "SUB"),
    (operator.mul, "MUL"),
    (operator.truediv, "DIV"),
]


# ==================================================================================================
#  np.float64 scalars: counted from either side
# ==================================================================================================
@pytest.mark.parametrize(("op", "flop_type_name"), _ARITHMETIC_OPS)
def test_counted_float_on_the_left_of_a_numpy_scalar_counts_and_stays_counted(
    op: Callable[[object, object], object], flop_type_name: str
):
    # --- arrange ----------------------
    counted = CountedFloat(6.0)
    numpy_scalar = np.float64(3.0)

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        result = op(counted, numpy_scalar)

    # --- assert -----------------------
    assert isinstance(result, CountedFloat)
    assert getattr(fcc.flop_counts(), flop_type_name) == 1
    assert fcc.flop_counts().total_count() == 1


@pytest.mark.parametrize(("op", "flop_type_name"), _ARITHMETIC_OPS)
def test_counted_float_on_the_right_of_a_numpy_scalar_counts_and_stays_counted(
    op: Callable[[object, object], object], flop_type_name: str
):
    # --- arrange ----------------------
    counted = CountedFloat(6.0)
    numpy_scalar = np.float64(3.0)

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        result = op(numpy_scalar, counted)

    # --- assert -----------------------
    assert isinstance(result, CountedFloat)
    assert getattr(fcc.flop_counts(), flop_type_name) == 1
    assert fcc.flop_counts().total_count() == 1


def test_weighted_sum_with_numpy_weights_counts_every_flop():
    """The motivating defect: numpy weights on the left used to swallow every multiply while the
    running total recovered the CountedFloat type, so the loss was invisible."""
    # --- arrange ----------------------
    weights = [np.float64(0.5), np.float64(0.25)]
    values = [CountedFloat(1.0), CountedFloat(2.0)]

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        total = CountedFloat(0.0)
        for weight, value in zip(weights, values, strict=True):
            total = total + weight * value

    # --- assert -----------------------
    assert isinstance(total, CountedFloat)
    assert fcc.flop_counts().MUL == 2
    assert fcc.flop_counts().ADD == 2


@pytest.mark.parametrize("order", ["counted_left", "counted_right"])
def test_counted_float_compared_against_a_numpy_scalar_counts(order: str):
    # --- arrange ----------------------
    counted = CountedFloat(1.0)
    numpy_scalar = np.float64(2.0)

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        if order == "counted_left":
            result = counted < numpy_scalar
        else:
            result = numpy_scalar > counted

    # --- assert -----------------------
    assert result is True
    assert fcc.flop_counts().COMP == 1


def test_counted_float_on_the_left_of_a_numpy_scalar_keeps_the_value_right():
    # --- arrange ----------------------
    counted = CountedFloat(6.0)
    numpy_scalar = np.float64(3.0)

    # --- act --------------------------
    quotient = counted / numpy_scalar

    # --- assert -----------------------
    assert quotient == 2.0


# ==================================================================================================
#  Everything else numpy: a loud boundary
# ==================================================================================================
@pytest.mark.parametrize(("op", "flop_type_name"), _ARITHMETIC_OPS)
@pytest.mark.parametrize("counted_side", ["left", "right"])
def test_mixing_with_a_numpy_array_raises(
    op: Callable[[object, object], object], flop_type_name: str, counted_side: str
):
    # --- arrange ----------------------
    counted = CountedFloat(2.0)
    array = np.array([1.0, 2.0])
    if counted_side == "left":
        left, right = counted, array
    else:
        left, right = array, counted

    # --- act / assert -----------------
    with pytest.raises(TypeError):
        op(left, right)


@pytest.mark.parametrize("scalar_type", [np.float32, np.int64], ids=["float32", "int64"])
def test_mixing_with_a_non_double_numpy_scalar_raises(scalar_type: type):
    """Only np.float64 subclasses float; other numpy scalar dtypes hit the same loud boundary."""
    # --- arrange ----------------------
    counted = CountedFloat(2.0)
    scalar = scalar_type(3)

    # --- act / assert -----------------
    with pytest.raises(TypeError):
        counted * scalar
    with pytest.raises(TypeError):
        scalar * counted


# ==================================================================================================
#  math.prod and math.sumprod with a numpy operand
# ==================================================================================================
_PRODUCT_FUNCTION_CALLS = [
    pytest.param(lambda x, numpy_operand: math.prod([x, numpy_operand]), id="prod"),
    pytest.param(lambda x, numpy_operand: math.prod([x], start=numpy_operand), id="prod start"),
    pytest.param(lambda x, numpy_operand: math.sumprod([x], [numpy_operand]), id="sumprod"),
]


@pytest.mark.parametrize("numpy_type", [np.float32, np.longdouble])
@pytest.mark.parametrize("call", _PRODUCT_FUNCTION_CALLS)
def test_product_functions_count_a_real_numpy_result(call: Callable[[float, object], object], numpy_type: type) -> None:
    """`math.prod` and `math.sumprod` count a numpy result that is a real number, and return a `CountedFloat`."""
    # --- act --------------------------
    with FlopCountingContext() as fcc:
        result = call(CountedFloat(3.0), numpy_type(2.0))

    # --- assert -----------------------
    assert fcc.flop_counts().total_count() == 1
    assert type(result) is CountedFloat
    assert result == 6.0


@pytest.mark.parametrize(
    "numpy_scalar",
    [
        np.complex64(1.0 + 2.0j),
        np.complex128(1.0 + 2.0j),
        # Converting a number of nanoseconds to a float loses the unit, and converting seconds raises an error.
        np.timedelta64(5, "ns"),
        np.timedelta64(5, "s"),
    ],
    ids=repr,
)
@pytest.mark.parametrize("call", _PRODUCT_FUNCTION_CALLS)
def test_product_functions_return_a_numpy_result_that_is_not_real_uncounted(
    call: Callable[[float, object], object], numpy_scalar: object
) -> None:
    """`math.prod` and `math.sumprod` return the same numpy scalar as for a plain float, and count nothing."""
    # --- arrange ----------------------
    expected = call(3.0, numpy_scalar)

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        result = call(CountedFloat(3.0), numpy_scalar)

    # --- assert -----------------------
    assert result == expected
    assert type(result) is type(expected)
    assert fcc.flop_counts().total_count() == 0


# Some numpy versions convert an array of 1 element to a float, so without the refusal its result would be
# returned as a `CountedFloat`.
@pytest.mark.parametrize("elements", [[1.0, 2.0], [1.0]])
@pytest.mark.parametrize("call", _PRODUCT_FUNCTION_CALLS)
def test_product_functions_refuse_a_numpy_array_and_count_nothing(
    call: Callable[[float, object], object], elements: list[float]
) -> None:
    """`math.prod` and `math.sumprod` raise a TypeError for a `CountedFloat` and a numpy array, and count nothing."""
    # --- arrange ----------------------
    array = np.array(elements)

    # --- act --------------------------
    with FlopCountingContext() as fcc, pytest.raises(TypeError, match="cannot combine a CountedFloat with a numpy"):
        call(CountedFloat(3.0), array)

    # --- assert -----------------------
    assert fcc.flop_counts().total_count() == 0
