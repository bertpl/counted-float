"""Verbosity.ERROR raises at every operation that WARNING would report as a line."""

import math
import pickle
import re

import pytest

from counted_float import (
    CountedFloat,
    FlopCountingContext,
    FlopCounts,
    UncountedOperationError,
    Verbosity,
)
from counted_float._core.counting.math_replacements_reporting import _UNCOUNTED_MATH
from tests.counting.conftest import FakeCountedFloat
from tests.counting.patched_math_names import UNCOUNTED_FUNCTION_NAMES

from .conftest import EXTRA_ARGUMENTS


# ==================================================================================================
#  What raises
# ==================================================================================================
@pytest.mark.parametrize("function_name", UNCOUNTED_FUNCTION_NAMES)
def test_every_uncounted_math_function_raises(function_name):
    """Each uncounted math function raises, naming itself, its consequence and a `file.py:lineno` location."""
    # --- arrange ----------------------
    arguments = (CountedFloat(2.5), *EXTRA_ARGUMENTS.get(function_name, ()))

    # --- act --------------------------
    with FlopCountingContext(verbosity=Verbosity.ERROR), pytest.raises(UncountedOperationError) as exc_info:
        # the name is resolved inside the context, where the replacements are installed
        getattr(math, function_name)(*arguments)

    # --- assert -----------------------
    assert exc_info.value.operation == function_name
    assert exc_info.value.consequence == _UNCOUNTED_MATH[function_name]
    assert re.fullmatch(r"[^:]+\.py:\d+", exc_info.value.location)


@pytest.mark.parametrize("function_name", UNCOUNTED_FUNCTION_NAMES)
def test_an_object_that_fakes_its_class_does_not_raise(function_name):
    """Only a real `CountedFloat` is reported, because an object that fakes its class is never counted."""
    # --- arrange ----------------------
    arguments = (FakeCountedFloat(2.5), *EXTRA_ARGUMENTS.get(function_name, ()))
    expected = getattr(math, function_name)(*arguments)

    # --- act --------------------------
    with FlopCountingContext(verbosity=Verbosity.ERROR):
        result = getattr(math, function_name)(*arguments)

    # --- assert -----------------------
    assert result == expected


def test_as_integer_ratio_raises():
    """`as_integer_ratio` raises, naming `"float.as_integer_ratio"` as the operation and its own consequence."""
    # --- act --------------------------
    with FlopCountingContext(verbosity=Verbosity.ERROR), pytest.raises(UncountedOperationError) as exc_info:
        CountedFloat(1.5).as_integer_ratio()

    # --- assert -----------------------
    assert exc_info.value.operation == "float.as_integer_ratio"
    assert exc_info.value.consequence == "its integer parts re-enter float math uncounted"


def test_the_error_locates_the_calling_line():
    """The error's location is the user's line, not a frame inside the library."""
    # --- arrange ----------------------
    x = CountedFloat(2.5)

    def call_ulp() -> float:
        return math.ulp(x)  # this is the calling line, co_firstlineno + 1

    calling_line = call_ulp.__code__.co_firstlineno + 1

    # --- act --------------------------
    with FlopCountingContext(verbosity=Verbosity.ERROR), pytest.raises(UncountedOperationError) as exc_info:
        call_ulp()

    # --- assert -----------------------
    assert exc_info.value.location == f"test_uncounted_errors.py:{calling_line}"


# ==================================================================================================
#  How it raises
# ==================================================================================================
def test_every_call_raises():
    """A call site raises on every call, where WARNING reports it once."""
    # --- arrange ----------------------
    x = CountedFloat(2.5)

    # --- act / assert -----------------
    with FlopCountingContext(verbosity=Verbosity.ERROR):
        for _ in range(3):
            with pytest.raises(UncountedOperationError):
                math.ulp(x)


def test_a_call_site_reported_at_warning_still_raises(logged_lines):
    """WARNING's record of reported call sites does not stop ERROR from raising."""
    # --- arrange ----------------------
    x = CountedFloat(2.5)

    def call_ulp() -> float:
        return math.ulp(x)  # both levels reach this one call site

    # --- act --------------------------
    with FlopCountingContext(verbosity=Verbosity.WARNING):
        call_ulp()
    with FlopCountingContext(verbosity=Verbosity.ERROR), pytest.raises(UncountedOperationError):
        call_ulp()

    # --- assert -----------------------
    (line,) = logged_lines()
    assert line.split()[:2] == ["WARN", "ulp"]


def test_the_replaced_function_does_not_run(make_probe_wrapper):
    """The error is raised before the replaced function runs."""
    # --- arrange ----------------------
    delegate_calls: list = []
    wrapper = make_probe_wrapper("probe_error", delegate_calls)

    # --- act --------------------------
    with FlopCountingContext(verbosity=Verbosity.ERROR), pytest.raises(UncountedOperationError):
        wrapper(CountedFloat(2.5))

    # --- assert -----------------------
    assert delegate_calls == []


def test_error_prints_nothing_and_counts_as_usual(logged_lines):
    """ERROR writes no line, and counts the countable operations as every level does."""
    # --- arrange ----------------------
    x = CountedFloat(2.5)

    # --- act --------------------------
    with FlopCountingContext(verbosity=Verbosity.ERROR) as ctx:
        _ = x * x
        with pytest.raises(UncountedOperationError):
            math.ulp(x)

    # --- assert -----------------------
    assert ctx.flop_counts() == FlopCounts(MUL=1)
    assert logged_lines() == []


@pytest.mark.parametrize("inner_level", [level for level in Verbosity if level is not Verbosity.ERROR])
def test_an_inner_context_at_another_level_suspends_error(inner_level):
    """The innermost context's level wins, as for every level, and ERROR resumes once the inner context exits."""
    # --- arrange ----------------------
    x = CountedFloat(2.5)

    # --- act / assert -----------------
    with FlopCountingContext(verbosity=Verbosity.ERROR):
        with FlopCountingContext(verbosity=inner_level):
            _ = math.ulp(x)
        with pytest.raises(UncountedOperationError):
            math.ulp(x)


# ==================================================================================================
#  The error itself
# ==================================================================================================
def test_the_message_names_the_operation_location_and_consequence():
    """The message reads as one sentence about the call that could not be counted."""
    # --- act --------------------------
    error = UncountedOperationError("frexp", "uncounted; result is a plain float", "algo.py:7")

    # --- assert -----------------------
    assert str(error) == "frexp at algo.py:7 could not be counted: uncounted; result is a plain float"


def test_the_error_survives_pickling():
    """Unpickling restores every field, the args and the message, as multiprocessing needs."""
    # --- arrange ----------------------
    error = UncountedOperationError("frexp", "uncounted; result is a plain float", "algo.py:7")

    # --- act --------------------------
    restored_error = pickle.loads(pickle.dumps(error))  # noqa: S301 -- the payload was pickled one line up

    # --- assert -----------------------
    assert (restored_error.operation, restored_error.consequence, restored_error.location) == (
        "frexp",
        "uncounted; result is a plain float",
        "algo.py:7",
    )
    assert restored_error.args == error.args == ("frexp", "uncounted; result is a plain float", "algo.py:7")
    assert str(restored_error) == str(error)
