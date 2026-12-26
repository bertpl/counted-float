"""These tests cover what the golden corpus and the property tests don't check about `CountedFloat`.

- The golden corpus, the table of operations in `golden/corpus/`, checks the counts, the result type and a
  few values of each operation.
- The property tests in `properties/test_numeric_contract_property.py` compare the values with those of a plain float.
"""

import math
import sys
import weakref
from fractions import Fraction

import pytest

from counted_float._core.counting.counted_float import CountedFloat


# ==================================================================================================
#  Text from str() and repr()
# ==================================================================================================
@pytest.mark.parametrize("f", [-1.0, 0.0, math.pi, math.e])
def test_counted_float_str_repr(f: float):
    # --- arrange ----------------------
    cf = CountedFloat(f)

    # --- act --------------------------
    cf_str = str(cf)
    cf_repr = repr(cf)

    # --- assert -----------------------
    assert cf_str == f"CountedFloat({f!s})", "String representation of CountedFloat is incorrect."
    assert cf_repr == f"CountedFloat({f!r})", "Repr representation of CountedFloat is incorrect."


# ==================================================================================================
#  Attributes, weak references and subclasses are refused
# ==================================================================================================
def test_counted_float_refuses_attribute_assignment_like_plain_float():
    """Empty slots enforce the drop-in-float contract: no per-instance attributes."""
    # --- arrange ----------------------
    cf = CountedFloat(1.5)

    # --- act / assert -----------------
    with pytest.raises(AttributeError):
        (1.5).attr = 1  # ty: ignore[unresolved-attribute] -- pinning plain float's refusal
    with pytest.raises(AttributeError):
        cf.attr = 1  # ty: ignore[unresolved-attribute] -- must refuse exactly like plain float
    assert not hasattr(cf, "__dict__")


def test_counted_float_refuses_weak_references_like_plain_float():
    """Empty slots enforce the drop-in-float contract: no weak references."""
    # --- arrange ----------------------
    cf = CountedFloat(1.5)

    # --- act / assert -----------------
    with pytest.raises(TypeError):
        weakref.ref(1.5)
    with pytest.raises(TypeError):
        weakref.ref(cf)


def test_counted_float_refuses_subclassing():
    """Sealed for type checkers and at runtime: no operator can carry a subtype through."""
    # --- act / assert -----------------
    with pytest.raises(TypeError, match="does not support subclassing"):
        type("Tagged", (CountedFloat,), {"__slots__": ()})
    assert CountedFloat.__final__ is True  # the marker @final leaves for type checkers


# ==================================================================================================
#  Reflected operators
# ==================================================================================================
@pytest.mark.parametrize(
    "method",
    ["__radd__", "__rsub__", "__rmul__", "__rtruediv__", "__rfloordiv__", "__rmod__", "__rdivmod__", "__rpow__"],
)
def test_reflected_op_returns_notimplemented_for_unsupported_operand(method: str) -> None:
    """A reflected method returns `NotImplemented` for an operand that the float operation can't handle.

    Python then tries the method of the left operand, if it hasn't done so yet, or raises a `TypeError`.
    """
    # --- act --------------------------
    result = getattr(CountedFloat(2.0), method)("not a number")

    # --- assert -----------------------
    assert result is NotImplemented


def test_operand_that_float_cannot_handle_computes_the_result_when_numpy_is_not_imported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An operator leaves a `Fraction` to the reflected operator of `Fraction`, also when numpy is not imported."""
    # --- arrange ----------------------
    monkeypatch.delitem(sys.modules, "numpy", raising=False)

    # --- act / assert -----------------
    assert CountedFloat(2.0) * Fraction(1, 2) == 1.0
