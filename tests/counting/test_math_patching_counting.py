import math

import pytest

from counted_float._core.counting.counted_float import CountedFloat
from counted_float._core.counting.math_patching import COUNTING_PATCHES

from .conftest import STDLIB_MATH_FUNCTIONS, FakeCountedFloat
from .patched_math_names import PATCHED_FUNCTION_NAMES


# ==================================================================================================
#  Patched math functions - stdlib contract for plain floats
# ==================================================================================================
@pytest.mark.parametrize(
    ("fname", "args"),
    [
        ("sqrt", (2.0,)),
        ("cbrt", (2.0,)),
        ("log", (2.0,)),
        ("log", (8.0, 2.0)),
        ("log2", (2.0,)),
        ("log10", (2.0,)),
        ("exp", (2.0,)),
        ("exp2", (2.0,)),
        ("pow", (2.0, 3.0)),
        ("pow", (2, 3)),
        ("sin", (2.0,)),
        ("cos", (2.0,)),
        ("tan", (2.0,)),
        ("asin", (0.5,)),
        ("acos", (0.5,)),
        ("atan", (0.5,)),
        ("atan2", (1.0, 2.0)),
        ("hypot", (3.0, 4.0)),
        ("expm1", (0.5,)),
        ("log1p", (0.5,)),
        ("fmod", (5.0, 3.0)),
        ("fabs", (-2.0,)),
        ("sinh", (0.5,)),
        ("cosh", (0.5,)),
        ("tanh", (0.5,)),
        ("asinh", (0.5,)),
        ("acosh", (2.0,)),
        ("atanh", (0.5,)),
        ("degrees", (2.0,)),
        ("radians", (90.0,)),
        ("dist", ((1.0, 2.0), (4.0, 6.0))),
        ("prod", ([2.0, 3.0, 4.0],)),
        ("prod", ([2, 3, 4],)),  # int-exactness of the original is preserved
        ("fsum", ([0.1] * 10,)),
        ("copysign", (3.0, -2.0)),
        ("hypot", (1.0, 2.0, 2.0)),
        ("hypot", (-3.0,)),
        # plain-float delegation paths for the special functions; their CountedFloat counting
        # paths are exercised by the golden corpus.
        ("gamma", (2.0,)),
        ("lgamma", (2.0,)),
        ("erf", (0.5,)),
        ("erfc", (0.5,)),
        ("remainder", (5.0, 3.0)),
    ],
)
def test_patched_math_functions_match_stdlib_for_plain_floats(thread_counter, fname, args):
    # --- arrange ----------------------
    patched = getattr(math, fname)  # fixture keeps a context active, so this is the replacement
    original = STDLIB_MATH_FUNCTIONS[fname]
    assert patched is not original

    # --- act --------------------------
    result = patched(*args)
    expected = original(*args)

    # --- assert -----------------------
    assert result == expected
    assert type(result) is type(expected)
    assert not isinstance(result, CountedFloat)


# ==================================================================================================
#  Patched math functions - delegation the corpus cannot observe
# ==================================================================================================
def test_prod_without_counted_values_forwards_a_non_default_start(thread_counter):
    # the all-plain path delegates to the original; it must forward `start`, not drop it
    # --- act / assert -----------------
    result = math.prod([2, 3, 4], start=10)
    assert result == 240  # 10 * 2 * 3 * 4, not the start-dropped 24
    assert thread_counter.total_count() == 0


def test_math_isclose_negative_tolerance_counts_nothing(thread_counter):
    # --- act / assert -----------------
    with pytest.raises(ValueError, match="tolerances must be non-negative"):
        math.isclose(CountedFloat(2.0), 2.5, rel_tol=-1.0)
    assert thread_counter.total_count() == 0  # compute-first contract: a raised call counts nothing


_FAKE = FakeCountedFloat(0.5)
_FAKE_PAIR = [_FAKE, _FAKE]
# The test below calls a function with 1 argument, _FAKE, unless this dict gives other arguments.
_FAKE_ARGS = {
    "acosh": (FakeCountedFloat(2.0),),
    "fma": (_FAKE, _FAKE, _FAKE),
    **dict.fromkeys(["fsum", "prod"], (_FAKE_PAIR,)),
    **dict.fromkeys(["dist", "sumprod"], (_FAKE_PAIR, _FAKE_PAIR)),
    **dict.fromkeys(
        ["atan2", "copysign", "fmax", "fmin", "fmod", "hypot", "isclose", "pow", "remainder"], (_FAKE, _FAKE)
    ),
}


@pytest.mark.parametrize(
    ("fname", "args", "kwargs"),
    [
        *[(fname, _FAKE_ARGS.get(fname, (_FAKE,)), {}) for fname in PATCHED_FUNCTION_NAMES],
        # these cases pass an optional argument
        ("isclose", (0.5, 0.75), {"rel_tol": _FAKE}),
        ("log", (_FAKE, _FAKE), {}),
        ("prod", ([0.5, 0.5],), {"start": _FAKE}),
    ],
)
def test_math_function_does_not_count_an_object_that_fakes_its_class(thread_counter, fname, args, kwargs):
    """Like the operators, a patched function counts only a real `CountedFloat`, not an object that fakes its class."""
    # --- arrange ----------------------
    expected = STDLIB_MATH_FUNCTIONS[fname](*args, **kwargs)

    # --- act --------------------------
    result = getattr(math, fname)(*args, **kwargs)

    # --- assert -----------------------
    assert result == expected
    assert type(result) is type(expected)
    assert thread_counter.total_count() == 0


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda constant_type: math.log(CountedFloat(8.0), constant_type(2.0)), id="log base"),
        pytest.param(lambda constant_type: math.log(constant_type(8.0), CountedFloat(2.0)), id="log operand"),
        pytest.param(lambda constant_type: math.pow(CountedFloat(3.0), constant_type(2.0)), id="pow exponent"),
        pytest.param(lambda constant_type: math.pow(constant_type(2.0), CountedFloat(3.0)), id="pow base"),
        pytest.param(
            lambda constant_type: math.prod([CountedFloat(3.0)] * 2, start=constant_type(1.0)), id="prod start"
        ),
        pytest.param(
            lambda constant_type: math.fma(constant_type(2.0), constant_type(3.0), CountedFloat(4.0)),
            id="fma factors",
            marks=pytest.mark.skipif(not hasattr(math, "fma"), reason="math.fma exists from Python 3.13"),
        ),
    ],
)
def test_an_object_that_fakes_its_class_is_a_constant_beside_a_counted_float(thread_counter, call):
    """Beside a `CountedFloat`, an object that fakes its class counts the same flops as a plain float."""
    # --- arrange ----------------------
    call(float)
    expected = thread_counter.flop_counts()
    thread_counter.reset()

    # --- act --------------------------
    call(FakeCountedFloat)

    # --- assert -----------------------
    assert expected.total_count() > 0
    assert thread_counter.flop_counts() == expected


# ==================================================================================================
#  Patched math functions - version-gated registration
# ==================================================================================================
def test_math_fma_registered_only_where_available():
    """math.fma is patched exactly on the interpreters that have it, and never elsewhere."""
    # --- act / assert -----------------
    assert ("fma" in COUNTING_PATCHES.replacements) == hasattr(math, "fma")


_PY315_NAMES = ["fmax", "fmin", "isnormal", "issubnormal", "signbit"]


@pytest.mark.parametrize("fname", _PY315_NAMES)
def test_py315_math_functions_registered_only_where_available(fname):
    """Each 3.15 callable is patched exactly on the interpreters that have it, and never elsewhere."""
    # --- act / assert -----------------
    assert (fname in COUNTING_PATCHES.replacements) == hasattr(math, fname)
