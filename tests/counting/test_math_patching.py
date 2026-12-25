import math
import subprocess
import sys

import pytest

from counted_float import FlopCountingContext
from counted_float._core.counting import math_originals, math_patching
from counted_float._core.counting.counted_float import CountedFloat

from .conftest import STDLIB_MATH_FUNCTIONS
from .patched_math_names import PATCHED_FUNCTION_NAMES


# ==================================================================================================
#  Patch lifecycle - math module untouched outside contexts, patched inside
# ==================================================================================================
def test_import_does_not_patch_math():
    # run in a fresh interpreter, so this test is independent of any context activity in this one
    code = (
        "import math; before = math.sqrt; import counted_float; "
        "assert math.sqrt is before, 'math.sqrt was patched at import time'"
    )
    subprocess.run([sys.executable, "-c", code], check=True)  # noqa: S603 -- fixed interpreter, literal code


@pytest.mark.parametrize("fname", PATCHED_FUNCTION_NAMES)
def test_math_module_patched_inside_context_only(fname):
    original = STDLIB_MATH_FUNCTIONS[fname]
    replacement = math_patching._PATCHES[fname]

    # --- before any context ---------------------
    assert getattr(math, fname) is original

    # --- inside (nested) contexts ---------------
    with FlopCountingContext():
        assert getattr(math, fname) is replacement
        with FlopCountingContext():
            assert getattr(math, fname) is replacement
        # still patched after the inner context exits
        assert getattr(math, fname) is replacement

    # --- after all contexts have exited ---------
    assert getattr(math, fname) is original


# ==================================================================================================
#  Playing nice with third-party math patches
# ==================================================================================================
def test_third_party_math_patches_are_delegated_through_and_restored():
    # a third party patches math.sqrt AFTER counted_float was imported; our patching must
    # delegate through that patch while active and restore it (not the stdlib) afterwards
    # --- arrange ----------------------
    stdlib_sqrt = STDLIB_MATH_FUNCTIONS["sqrt"]
    third_party_calls = []

    def third_party_sqrt(x):
        third_party_calls.append(float(x))
        return stdlib_sqrt(x)

    math.sqrt = third_party_sqrt
    try:
        # --- act / assert -------------
        with FlopCountingContext() as ctx:
            result = math.sqrt(CountedFloat(4.0))

        assert isinstance(result, CountedFloat)
        assert result == 2.0
        assert ctx.flop_counts().SQRT == 1
        assert third_party_calls == [4.0]  # our replacement delegated through the 3rd-party patch
        assert math.sqrt is third_party_sqrt  # ...and restored it, not the stdlib function
    finally:
        math.sqrt = stdlib_sqrt


# ==================================================================================================
#  Behavior outside a counting context
# ==================================================================================================
def test_math_functions_do_not_count_outside_context():
    # no context active here: math.* functions are the stdlib originals, so a CountedFloat input
    # produces a plain float and no counts (operator-based contagion is unaffected by this)
    # --- arrange ----------------------
    cf = CountedFloat(4.0)

    # --- act --------------------------
    result = math.sqrt(cf)

    # --- assert -----------------------
    assert result == 2.0
    assert not isinstance(result, CountedFloat)


# ==================================================================================================
#  Patch snapshot capture and restore
# ==================================================================================================
def test_unbalanced_remove_math_patches_does_not_clobber_a_later_patch():
    """An unbalanced removal must not re-apply the snapshot over a third-party patch."""
    # --- arrange ----------------------
    with FlopCountingContext():
        pass  # patches applied and restored; the snapshot has served its purpose

    def third_party_sqrt(x: float) -> float:
        return x

    original_sqrt = math.sqrt
    math.sqrt = third_party_sqrt  # ty: ignore[invalid-assignment]

    # --- act --------------------------
    try:
        math_patching.remove_math_patches()  # unbalanced: no context is open
        survived = math.sqrt is third_party_sqrt
    finally:
        math.sqrt = original_sqrt  # ty: ignore[invalid-assignment]

    # --- assert -----------------------
    assert survived


def test_capture_originals_keeps_both_original_tables_in_sync():
    """For every patched function, `math_originals` and `_saved_originals` must hold the same original function.

    The originals are captured twice over: in `math_originals`, whose functions the counting
    replacements call, and in a dict that is used to restore `math` afterwards. If the 2 differed for
    a function, its replacement would call another function than the one that is restored later.
    """
    # --- act --------------------------
    math_patching._capture_originals()

    # --- assert -----------------------
    for name in math_patching._PATCHES:
        delegation_target = getattr(math_originals, name, None)
        assert delegation_target is not None, f"no math_originals.{name} for patched '{name}'"
        assert delegation_target is math_patching._saved_originals[name], (
            f"math_originals.{name} does not match the restoration snapshot for '{name}'"
        )


# ==================================================================================================
#  Version-gated stand-ins and teardown guard
# ==================================================================================================
@pytest.mark.parametrize("fname", ["fma", "fmax", "fmin", "isnormal", "issubnormal", "signbit"])
def test_version_gated_stand_in_raises(fname: str) -> None:
    # the stand-ins exist so that every name in math_originals is callable on a Python version whose `math`
    # lacks the function; calling one must raise NotImplementedError, because a silently returned value would
    # be wrong
    # --- arrange ----------------------
    stand_in = getattr(math_originals, f"_math_{fname}_unavailable")

    # --- act / assert -----------------
    with pytest.raises(NotImplementedError, match=rf"math\.{fname}"):
        stand_in(1.0, 2.0, 3.0)


def test_remove_uncounted_math_patches_is_a_noop_when_none_installed() -> None:
    # the guard returns early when no thread is reporting, so there is nothing to undo
    # --- arrange ----------------------
    assert math_patching._reporting_thread_count == 0

    # --- act / assert -----------------
    # Removing patches that were never applied must not raise or touch the math module.
    math_patching.remove_uncounted_math_patches()
    assert math_patching._reporting_thread_count == 0
