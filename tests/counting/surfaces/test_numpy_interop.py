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
@pytest.mark.parametrize(
    "op",
    [
        *(operator.add, operator.sub, operator.mul, operator.truediv, operator.floordiv, operator.mod, operator.pow),
        *(operator.lt, operator.le, operator.gt, operator.ge, divmod),
    ],
)
@pytest.mark.parametrize(
    "numpy_operand",
    [
        np.array([1.0, 2.0]),
        np.array(3.0),
        # Without a refusal by `CountedFloat`, the types below compute an uncounted result on some numpy versions.
        np.array([[1.0, 2.0], [3.0, 4.0]]).view(np.matrix),  # calling `np.matrix` gives a deprecation warning
        np.ma.array([1.0, 2.0]),
        np.float16(3.0),
        np.float32(3.0),
        np.longdouble(3.0),
        np.complex64(3.0),
        np.complex128(3.0),
        np.int64(3),
    ],
    ids=lambda operand: f"{type(operand).__name__}-{np.ndim(operand)}d",
)
def test_counted_float_on_the_left_refuses_a_numpy_operand_other_than_np_float64(
    op: Callable[[object, object], object], numpy_operand: object
) -> None:
    """With a numpy operand on the right, an operator raises the error of `CountedFloat`, and counts nothing."""
    # --- act --------------------------
    with FlopCountingContext() as fcc, pytest.raises(TypeError, match="CountedFloat does not support an operand of"):
        op(CountedFloat(2.0), numpy_operand)

    # --- assert -----------------------
    assert fcc.flop_counts().total_count() == 0


@pytest.mark.parametrize("has_fake_ndarray_class", [True, False])
def test_counted_float_on_the_left_leaves_an_object_with_an_unusual_dunder_class_to_its_own_operator(
    has_fake_ndarray_class: bool,
) -> None:
    """An operand that is no numpy object computes the result, even if its `__class__` is `np.ndarray` or raises."""

    # --- arrange ----------------------
    class Operand:
        """An `Operand` is not a numpy object, and supports only `other + operand`."""

        @property
        def __class__(self) -> type:
            """Return `np.ndarray`, or raise a RuntimeError."""
            if has_fake_ndarray_class:
                return np.ndarray
            else:
                raise RuntimeError("this object has no class")

        def __radd__(self, other: object) -> str:
            """Return a text that shows that Python called this method."""
            return "computed by the operand"

    # --- act / assert -----------------
    assert CountedFloat(2.0) + Operand() == "computed by the operand"


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(lambda x: np.float32(2.0) == x, id="float32 == x"),
        pytest.param(lambda x: x != np.array([2.0]), id="x != array"),
        pytest.param(lambda x: np.ones((2, 2)).view(np.matrix) * x, id="matrix * x"),
        pytest.param(lambda x: operator.imul(np.ones((2, 2)).view(np.matrix), x), id="matrix *= x"),
        pytest.param(lambda x: np.ma.array([1.0, 2.0]) < x, id="masked < x"),
        pytest.param(lambda x: operator.iadd(np.ma.array([1.0, 2.0]), x), id="masked += x"),
        pytest.param(lambda x: np.dot(np.array([1.0, 2.0]), x), id="np.dot"),
    ],
)
def test_operations_that_the_docs_list_as_uncounted_do_not_raise(operation: Callable[[float], object]) -> None:
    """Operations that docs/known_limitations.md lists as not raising an error return a result, and count nothing.

    `array **= x` is not tested, because whether it raises an error depends on the numpy version.
    """
    # --- act --------------------------
    with FlopCountingContext() as fcc:
        operation(CountedFloat(2.0))

    # --- assert -----------------------
    assert fcc.flop_counts().total_count() == 0


@pytest.mark.parametrize("op", [op for op, _ in _ARITHMETIC_OPS])
@pytest.mark.parametrize(
    "numpy_operand", [np.array([1.0, 2.0]), np.float32(3.0), np.int64(3)], ids=["ndarray", "float32", "int64"]
)
def test_counted_float_on_the_right_of_a_numpy_operand_other_than_np_float64_raises(
    op: Callable[[object, object], object], numpy_operand: object
) -> None:
    """An operator raises a TypeError for a numpy operand on the left that is not an `np.float64`."""
    # --- act / assert -----------------
    with pytest.raises(TypeError):
        op(numpy_operand, CountedFloat(2.0))


# ==================================================================================================
#  math.prod and math.sumprod with a numpy operand
# ==================================================================================================
_PRODUCT_FUNCTION_CALLS = [
    pytest.param(lambda x, numpy_operand: math.prod([x, numpy_operand]), id="prod"),
    pytest.param(lambda x, numpy_operand: math.prod([x], start=numpy_operand), id="prod start"),
    pytest.param(lambda x, numpy_operand: math.sumprod([x], [numpy_operand]), id="sumprod"),
]


@pytest.mark.parametrize("scalar_type", [np.float32, np.longdouble])
@pytest.mark.parametrize("call", _PRODUCT_FUNCTION_CALLS)
def test_product_functions_count_a_real_numpy_result(
    call: Callable[[float, object], object], scalar_type: type
) -> None:
    """`math.prod` and `math.sumprod` count a numpy result that is a real number, and return a `CountedFloat`."""
    # --- act --------------------------
    with FlopCountingContext() as fcc:
        result = call(CountedFloat(3.0), scalar_type(2.0))

    # --- assert -----------------------
    assert fcc.flop_counts().total_count() == 1
    assert type(result) is CountedFloat
    assert result == 6.0


@pytest.mark.parametrize(
    "numpy_scalar",
    [
        np.complex64(1.0 + 2.0j),
        np.complex128(1.0 + 2.0j),
        # `float()` turns a timedelta64 in nanoseconds into a number without a unit, and raises an error for a
        # timedelta64 in seconds.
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


# Some numpy versions can convert an array of 1 element to a float. If `math.prod` and `math.sumprod` did not
# check for arrays, they would return such an array as a `CountedFloat`.
@pytest.mark.parametrize("array", [np.array([1.0, 2.0]), np.array([1.0]), np.ma.array([1.0, 2.0])], ids=repr)
@pytest.mark.parametrize("call", _PRODUCT_FUNCTION_CALLS)
def test_product_functions_refuse_a_numpy_array_and_count_nothing(
    call: Callable[[float, object], object], array: np.ndarray
) -> None:
    """`math.prod` and `math.sumprod` raise a TypeError for a `CountedFloat` and a numpy array, and count nothing."""
    # --- act --------------------------
    with FlopCountingContext() as fcc, pytest.raises(TypeError, match="cannot combine a CountedFloat with a numpy"):
        call(CountedFloat(3.0), array)

    # --- assert -----------------------
    assert fcc.flop_counts().total_count() == 0
