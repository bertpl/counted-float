import math
import sys
import threading
from collections.abc import Callable
from types import SimpleNamespace

import pytest

from counted_float._core.counting import context_managers
from counted_float._core.counting.context_managers import (
    _PAUSE_CROSS_THREAD_MESSAGE,
    FlopCountingContext,
    PauseFlopCounting,
)
from counted_float._core.counting.counted_float import CountedFloat
from counted_float._core.counting.math_patching import COUNTING_PATCHES, REPORTING_PATCHES, MathPatchSet
from counted_float._core.counting.thread_counter import THREAD_COUNTER, ThreadLocalFlopCounter
from counted_float._core.counting.verbosity import Verbosity
from counted_float._core.models import FlopCounts

from .utils import call_in_thread


# ==================================================================================================
#  FlopCountingContext
# ==================================================================================================
def test_flop_counting_context_construction():
    FlopCountingContext()


@pytest.mark.parametrize("level", list(Verbosity))
def test_flop_counting_context_accepts_the_value_of_a_verbosity_level(level: Verbosity) -> None:
    """A plain string such as "error" sets the same level as the enum member."""
    # --- act --------------------------
    with FlopCountingContext(str(level.value)):
        verbosity = THREAD_COUNTER.verbosity()

    # --- assert -----------------------
    assert verbosity is level


@pytest.mark.parametrize("verbosity", ["loud", "ERROR", "", None])
def test_flop_counting_context_refuses_an_unknown_verbosity(verbosity: str | None) -> None:
    """An argument that is neither a level nor the value of one raises an error when the context is created."""
    # --- act / assert -----------------
    with pytest.raises(ValueError, match="is not a valid Verbosity"):
        FlopCountingContext(verbosity)


def test_flop_counting_context_is_active():
    # --- arrange ----------------------
    fcc = FlopCountingContext()

    # --- act --------------------------
    is_active_before = fcc.is_active()
    with fcc:
        is_active_while = fcc.is_active()
    is_active_after = fcc.is_active()

    # --- assert -----------------------
    # identity checks: is_active() is a public predicate, so it returns real bools, not
    # falsy/truthy stand-ins
    assert is_active_before is False
    assert is_active_while is True
    assert is_active_after is False


def test_flop_counting_context_counting_basic():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)

    # --- act --------------------------
    _ = cf1 / cf2  # should not be counted
    with FlopCountingContext() as fcc:
        _ = cf1 + cf2  # should be counted
    _ = cf1 * cf2  # should not be counted

    flop_counts = fcc.flop_counts()

    # --- assert -----------------------
    assert flop_counts.total_count() == 1
    assert flop_counts.ADD == 1


def test_flop_counting_context_counting_nested():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)

    # --- act --------------------------
    _ = cf1 / cf2  # should not be counted
    with FlopCountingContext() as fcc1:
        _ = cf1 + cf2  # should be counted in fcc1
        with FlopCountingContext() as fcc2:
            _ = cf1 * cf2  # should be counted in fcc1 & fcc2
        _ = cf1**cf2  # should be counted in fcc1

    flop_counts_1 = fcc1.flop_counts()
    flop_counts_2 = fcc2.flop_counts()

    # --- assert -----------------------
    # check fcc1 counts
    assert flop_counts_1.total_count() == 3
    assert flop_counts_1.ADD == 1
    assert flop_counts_1.MUL == 1
    assert flop_counts_1.POW == 1

    # check fcc2 counts
    assert flop_counts_2.total_count() == 1
    assert flop_counts_2.MUL == 1


def test_flop_counting_context_pause_resume_basic():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        # --- part 1 -----------------------------
        is_active_1 = fcc.is_active()
        _ = cf1 + cf2  # should be counted

        # --- part 2 -----------------------------
        fcc.pause()
        is_active_2 = fcc.is_active()
        _ = cf1 * cf2  # should not be counted

        # --- part 3 -----------------------------
        fcc.resume()
        is_active_3 = fcc.is_active()
        _ = cf1**cf2  # should be counted

        # --- part 4 -----------------------------
        fcc.pause()  # pause one last time, to check it works to exit like this
        is_active_4 = fcc.is_active()
        _ = cf1 - cf2  # should not be counted

    is_active_5 = fcc.is_active()

    flop_counts = fcc.flop_counts()

    # --- assert -----------------------
    assert flop_counts.total_count() == 2
    assert flop_counts.ADD == 1
    assert flop_counts.POW == 1
    assert is_active_1
    assert not is_active_2
    assert is_active_3
    assert not is_active_4
    assert not is_active_5


def test_flop_counting_context_pause_resume_nested():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)

    # --- act --------------------------
    with FlopCountingContext() as fcc1, FlopCountingContext() as fcc2:
        _ = cf1 + cf2  # should be counted in fcc1 & fcc2
        fcc2.pause()
        _ = cf1 * cf2  # should be counted in fcc1, not in fcc2
        fcc2.resume()
        _ = cf1**cf2  # should be counted in fcc1 & fcc2
        fcc1.pause()
        _ = cf1 - cf2  # should be counted in fcc2, not in fcc1
        fcc2.pause()
        _ = cf1 / cf2  # should not be counted in either fcc1 or fcc2

    flop_counts_1 = fcc1.flop_counts()
    flop_counts_2 = fcc2.flop_counts()

    # --- assert -----------------------
    assert flop_counts_1.total_count() == 3
    assert flop_counts_1.ADD == 1
    assert flop_counts_1.MUL == 1
    assert flop_counts_1.POW == 1
    assert flop_counts_2.total_count() == 3
    assert flop_counts_2.ADD == 1
    assert flop_counts_2.POW == 1
    assert flop_counts_2.SUB == 1


def test_flop_counting_context_flop_counts_advanced():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        flop_counts_1 = fcc.flop_counts()
        _ = cf1 + cf2
        flop_counts_2 = fcc.flop_counts()
        _ = cf1 * cf2
        flop_counts_3 = fcc.flop_counts()
    flop_counts_4 = fcc.flop_counts()

    # --- assert -----------------------
    assert flop_counts_1.total_count() == 0
    assert flop_counts_2.total_count() == 1
    assert flop_counts_3.total_count() == 2
    assert flop_counts_4.total_count() == 2


# ==================================================================================================
#  PauseFlopCounting
# ==================================================================================================
def test_pause_flop_counting():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)

    # --- act --------------------------
    with FlopCountingContext() as fcc1, FlopCountingContext() as fcc2:
        _ = cf1 + cf2  # should be counted in fcc1 & fcc2
        with PauseFlopCounting():
            _ = cf1 / cf2  # should be counted anywhere
            with FlopCountingContext() as fcc3:
                _ = cf1 * cf2  # should be counted anywhere

    flop_counts_1 = fcc1.flop_counts()
    flop_counts_2 = fcc2.flop_counts()
    flop_counts_3 = fcc3.flop_counts()

    # --- assert -----------------------
    assert flop_counts_1.total_count() == 1
    assert flop_counts_2.total_count() == 1
    assert flop_counts_3.total_count() == 0


def test_pause_flop_counting_nested():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        with PauseFlopCounting():
            with PauseFlopCounting():
                _ = cf1 + cf2  # should not be counted (doubly paused)
            _ = cf1 * cf2  # should not be counted (still inside outer pause)
        _ = cf1 / cf2  # should be counted (both pauses exited)

    # --- assert -----------------------
    flop_counts = fcc.flop_counts()
    assert flop_counts.ADD == 0
    assert flop_counts.MUL == 0
    assert flop_counts.DIV == 1


def test_pause_flop_counting_restores_paused_state():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        THREAD_COUNTER.pause()
        with PauseFlopCounting():
            pass
        _ = cf1 + cf2  # should not be counted: counter was already paused before the with-block
        THREAD_COUNTER.resume()
        _ = cf1 * cf2  # should be counted

    # --- assert -----------------------
    flop_counts = fcc.flop_counts()
    assert flop_counts.ADD == 0
    assert flop_counts.MUL == 1


def test_pause_flop_counting_reentry_of_open_instance_refused():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)
    pause = PauseFlopCounting()

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        with pause:
            # re-entering the same instance while its own block is still open
            with pytest.raises(RuntimeError, match="already active"), pause:
                pass
            _ = cf1 + cf2  # still inside the open pause: not counted

        # the refusal left the open block's saved state untouched, so its exit resumed counting
        _ = cf1 * cf2  # should be counted

    # --- assert -----------------------
    flop_counts = fcc.flop_counts()
    assert flop_counts.ADD == 0
    assert flop_counts.MUL == 1


def test_pause_flop_counting_sequential_reuse_of_one_instance():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)
    pause = PauseFlopCounting()

    # --- act --------------------------
    with FlopCountingContext() as fcc:
        with pause:
            _ = cf1 + cf2  # should not be counted
        _ = cf1 * cf2  # should be counted
        with pause:  # same instance, previous block closed
            _ = cf1 - cf2  # should not be counted
        _ = cf1 / cf2  # should be counted

    # --- assert -----------------------
    flop_counts = fcc.flop_counts()
    assert flop_counts.ADD == 0
    assert flop_counts.SUB == 0
    assert flop_counts.MUL == 1
    assert flop_counts.DIV == 1


def test_flop_counting_context_reentrant_same_instance():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)
    fcc = FlopCountingContext()

    # --- act --------------------------
    with fcc:
        _ = cf1 + cf2
        with fcc:  # re-entering the same instance
            _ = cf1 + cf2
        _ = cf1 + cf2  # still inside the outer block, so still counted

    # --- assert -----------------------
    assert fcc.flop_counts().ADD == 3


def test_flop_counting_context_reentrant_keeps_math_patched_until_outermost_exit():
    # --- arrange ----------------------
    cf1 = CountedFloat(4.0)
    fcc = FlopCountingContext()

    # --- act --------------------------
    with fcc:
        with fcc:
            pass
        _ = math.sqrt(cf1)  # the inner exit must not have unpatched math

    # --- assert -----------------------
    # counting the sqrt at all proves math was still patched after the inner exit
    assert fcc.flop_counts().SQRT == 1


def test_flop_counting_context_entered_three_times_counts_until_the_outermost_exit() -> None:
    """Counting goes on after the inner blocks close, and stops when the outermost one closes."""
    # --- arrange ----------------------
    x = CountedFloat(4.0)
    fcc = FlopCountingContext()

    # --- act --------------------------
    with fcc:
        with fcc:
            with fcc:
                pass
            _ = math.sqrt(x)
        _ = math.sqrt(x)
    _ = x + 1.0  # this addition comes after the outermost exit, so it must not be counted

    # --- assert -----------------------
    assert fcc.flop_counts() == FlopCounts(SQRT=2)


def test_flop_counting_context_sequential_reuse_accumulates_and_excludes_the_gap():
    # --- arrange ----------------------
    cf1 = CountedFloat(1.0)
    cf2 = CountedFloat(2.0)
    fcc = FlopCountingContext()

    # --- act --------------------------
    with fcc:
        _ = cf1 + cf2
    _ = cf1 * cf2  # between the blocks: must not be counted
    with fcc:
        _ = cf1 + cf2

    # --- assert -----------------------
    flop_counts = fcc.flop_counts()
    assert flop_counts.ADD == 2
    assert flop_counts.MUL == 0


@pytest.mark.parametrize("action", ["pause", "resume"])
def test_flop_counting_context_pause_resume_outside_with_block_raises(action: str):
    # --- arrange ----------------------
    fcc = FlopCountingContext()

    # --- act / assert -----------------
    # full-message matches: the error must name the refused call exactly
    message = rf"^cannot {action}\(\) a FlopCountingContext outside its 'with' block$"
    with pytest.raises(RuntimeError, match=message):
        getattr(fcc, action)()  # never entered

    with fcc:
        pass

    with pytest.raises(RuntimeError, match=message):
        getattr(fcc, action)()  # already exited


@pytest.mark.parametrize("was_entered", [False, True])
def test_flop_counting_context_exit_without_an_open_block_raises_and_changes_nothing(was_entered: bool):
    # --- arrange ----------------------
    fcc = FlopCountingContext()
    if was_entered:
        with fcc:
            pass

    # --- act --------------------------
    with FlopCountingContext() as other_fcc:
        with pytest.raises(RuntimeError, match=r"^cannot exit\(\) a FlopCountingContext outside its 'with' block$"):
            fcc.__exit__(None, None, None)
        math.sqrt(CountedFloat(2.0))
    with fcc:
        math.sqrt(CountedFloat(2.0))

    # --- assert -----------------------
    assert other_fcc.flop_counts().SQRT == 1  # the other open context still counts `math` functions
    assert fcc.flop_counts().SQRT == 1  # a later block of `fcc` still counts them too


@pytest.mark.parametrize("was_entered", [False, True])
def test_pause_flop_counting_exit_without_an_open_block_raises_and_changes_nothing(was_entered: bool) -> None:
    """The error doesn't mention another thread, and a pause that is open at that moment stays open."""
    # --- arrange ----------------------
    pause = PauseFlopCounting()
    if was_entered:
        with pause:
            pass

    # --- act / assert -----------------
    with PauseFlopCounting():
        with pytest.raises(RuntimeError, match=r"^cannot exit\(\) a PauseFlopCounting outside its 'with' block$"):
            pause.__exit__(None, None, None)
        assert not THREAD_COUNTER.is_active()


def test_pause_flop_counting_exit_from_another_thread_names_the_confinement():
    # --- arrange ----------------------
    errors: list[Exception] = []

    # --- act --------------------------
    with PauseFlopCounting() as pause:

        def exit_elsewhere() -> None:
            try:
                pause.__exit__(None, None, None)
            except RuntimeError as error:
                errors.append(error)

        worker = threading.Thread(target=exit_elsewhere)
        worker.start()
        worker.join()

    # --- assert -----------------------
    (error,) = errors
    assert str(error) == _PAUSE_CROSS_THREAD_MESSAGE


# ==================================================================================================
#  Interrupted opening and closing
# ==================================================================================================
# `test_interrupted_contexts.py` interrupts every step. These tests interrupt only chosen calls, but they also
# run under mutation testing, where that file can't.
def _raise_keyboard_interrupt() -> None:
    """Raise the exception that Python raises at Ctrl-C."""
    raise KeyboardInterrupt


def _schedule_after_next_call(
    monkeypatch: pytest.MonkeyPatch, owner: type, method_name: str, action: Callable[[], object]
) -> None:
    """Run an action once, right after the next call of a method, as a signal handler or another thread could."""
    method = getattr(owner, method_name)

    def call_method_then_run_action(*args: object) -> object:
        """Restore the original method, call it, and then run the action."""
        monkeypatch.setattr(owner, method_name, method)
        result = method(*args)
        action()
        return result

    monkeypatch.setattr(owner, method_name, call_method_then_run_action)


@pytest.mark.parametrize(
    ("owner", "method_name"),
    [
        (MathPatchSet, "add_context"),
        (ThreadLocalFlopCounter, "set_verbosity"),
        (ThreadLocalFlopCounter, "flop_counts"),
    ],
)
def test_flop_counting_context_interrupted_while_opening(
    monkeypatch: pytest.MonkeyPatch, owner: type, method_name: str
) -> None:
    """The interrupt undoes the opening, and the context can count again."""
    # --- arrange ----------------------
    x = CountedFloat(4.0)
    math_functions = vars(math).copy()
    fcc = FlopCountingContext(Verbosity.WARNING)
    with fcc:
        _ = x + 1.0

    # --- act --------------------------
    _schedule_after_next_call(monkeypatch, owner, method_name, _raise_keyboard_interrupt)
    with pytest.raises(KeyboardInterrupt), fcc:
        pytest.fail("the with-block must not start")

    # --- assert -----------------------
    assert not fcc.is_active()
    assert vars(math) == math_functions
    assert THREAD_COUNTER.verbosity() is Verbosity.OFF
    with fcc:
        _ = math.sqrt(x)
    assert fcc.flop_counts() == FlopCounts(ADD=1, SQRT=1)


def test_flop_counting_context_interrupted_again_while_the_opening_is_undone(monkeypatch: pytest.MonkeyPatch) -> None:
    """After 2 interrupts, the instance is not left open: its next block counts, and closes completely."""
    # --- arrange ----------------------
    fcc = FlopCountingContext()

    # --- act --------------------------
    _schedule_after_next_call(monkeypatch, MathPatchSet, "add_context", _raise_keyboard_interrupt)
    _schedule_after_next_call(monkeypatch, MathPatchSet, "remove_context", _raise_keyboard_interrupt)
    with pytest.raises(KeyboardInterrupt), fcc:
        pytest.fail("the with-block must not start")
    with fcc:
        _ = CountedFloat(4.0) + 1.0

    # --- assert -----------------------
    assert not fcc.is_active()
    assert fcc.flop_counts() == FlopCounts(ADD=1)


@pytest.mark.parametrize(
    ("owner", "method_name"),
    [
        (MathPatchSet, "remove_context"),
        (ThreadLocalFlopCounter, "set_verbosity"),
        (ThreadLocalFlopCounter, "flop_counts"),
    ],
)
def test_flop_counting_context_interrupted_while_closing(
    monkeypatch: pytest.MonkeyPatch, owner: type, method_name: str
) -> None:
    """The interrupt is raised again after the closing is complete, and the context keeps its counts."""
    # --- arrange ----------------------
    x = CountedFloat(4.0)
    math_functions = vars(math).copy()
    fcc = FlopCountingContext(Verbosity.WARNING)
    fcc.__enter__()
    _ = math.sqrt(x)

    # --- act --------------------------
    _schedule_after_next_call(monkeypatch, owner, method_name, _raise_keyboard_interrupt)
    with pytest.raises(KeyboardInterrupt):
        fcc.__exit__(None, None, None)

    # --- assert -----------------------
    assert not fcc.is_active()
    assert vars(math) == math_functions
    assert THREAD_COUNTER.verbosity() is Verbosity.OFF
    assert fcc.flop_counts() == FlopCounts(SQRT=1)
    with pytest.raises(RuntimeError, match="outside its 'with' block"):
        fcc.pause()


@pytest.mark.parametrize("was_paused", [False, True])
@pytest.mark.parametrize("is_reused", [False, True])
@pytest.mark.parametrize("method_name", ["is_active", "pause"])
def test_pause_flop_counting_interrupted_while_opening(
    monkeypatch: pytest.MonkeyPatch, method_name: str, is_reused: bool, was_paused: bool
) -> None:
    """The interrupt restores the state of the thread counter, and the instance can be used again."""
    # --- arrange ----------------------
    pause = PauseFlopCounting()
    if is_reused:
        with pause:
            pass
    if was_paused:
        THREAD_COUNTER.pause()

    # --- act --------------------------
    try:
        _schedule_after_next_call(monkeypatch, ThreadLocalFlopCounter, method_name, _raise_keyboard_interrupt)
        with pytest.raises(KeyboardInterrupt), pause:
            pytest.fail("the with-block must not start")
        is_paused_after = not THREAD_COUNTER.is_active()
        with pause:
            is_paused_inside = not THREAD_COUNTER.is_active()
    finally:
        THREAD_COUNTER.resume()

    # --- assert -----------------------
    assert is_paused_after is was_paused
    assert is_paused_inside


def test_pause_flop_counting_interrupted_again_while_the_opening_is_undone(monkeypatch: pytest.MonkeyPatch) -> None:
    """After 2 interrupts, the instance is not left open, so it can be entered again."""
    # --- arrange ----------------------
    pause = PauseFlopCounting()

    def interrupt_twice() -> None:
        """Raise an interrupt now, and another one when the undoing of the opening has resumed the counting."""
        _schedule_after_next_call(monkeypatch, ThreadLocalFlopCounter, "resume", _raise_keyboard_interrupt)
        raise KeyboardInterrupt

    # --- act --------------------------
    _schedule_after_next_call(monkeypatch, ThreadLocalFlopCounter, "pause", interrupt_twice)
    with pytest.raises(KeyboardInterrupt), pause:
        pytest.fail("the with-block must not start")
    with pause:
        is_paused_inside = not THREAD_COUNTER.is_active()

    # --- assert -----------------------
    assert is_paused_inside
    assert THREAD_COUNTER.is_active()


def test_pause_flop_counting_interrupted_while_closing(monkeypatch: pytest.MonkeyPatch) -> None:
    """The interrupt is raised again after counting is resumed, and the instance can be used again."""
    # --- arrange ----------------------
    pause = PauseFlopCounting()

    # --- act --------------------------
    with pytest.raises(KeyboardInterrupt), pause:
        _schedule_after_next_call(monkeypatch, ThreadLocalFlopCounter, "resume", _raise_keyboard_interrupt)

    # --- assert -----------------------
    assert THREAD_COUNTER.is_active()
    with pause:
        assert not THREAD_COUNTER.is_active()
    assert THREAD_COUNTER.is_active()


@pytest.mark.parametrize("verbosity", list(Verbosity))
def test_pause_flop_counting_does_not_stay_paused_after_a_recursion_error(verbosity: Verbosity) -> None:
    """A block that is opened just below the recursion limit can also be closed."""

    # --- arrange ----------------------
    def pause_and_recurse() -> None:
        """Open and close a block at every stack depth up to the recursion limit."""
        with PauseFlopCounting():
            pass
        pause_and_recurse()

    # --- act --------------------------
    with FlopCountingContext(verbosity) as fcc:
        with pytest.raises(RecursionError):
            pause_and_recurse()
        is_active_after = THREAD_COUNTER.is_active()
        THREAD_COUNTER.resume()  # if this test fails, later tests on this thread must still count
        _ = CountedFloat(4.0) + 1.0

    # --- assert -----------------------
    assert is_active_after
    assert fcc.flop_counts() == FlopCounts(ADD=1)


@pytest.mark.parametrize("outer_verbosity", list(Verbosity))
@pytest.mark.parametrize("verbosity", list(Verbosity))
def test_flop_counting_context_closes_after_a_recursion_error(verbosity: Verbosity, outer_verbosity: Verbosity) -> None:
    """At any distance from the recursion limit, a failed block restores `math`, and its instance counts again."""

    # --- arrange ----------------------
    def open_and_close_at_depth(fcc: FlopCountingContext, depth: int) -> None:
        """Open and close the context, after adding the given number of stack frames."""
        if depth > 0:
            open_and_close_at_depth(fcc, depth - 1)
        else:
            with fcc:
                pass

    math_functions = vars(math).copy()
    n_errors = 0
    failures = []

    # --- act --------------------------
    for depth in range(sys.getrecursionlimit()):
        fcc = FlopCountingContext(verbosity)
        with FlopCountingContext(outer_verbosity):
            try:
                open_and_close_at_depth(fcc, depth)
            except RecursionError:
                n_errors += 1
            else:
                continue
        is_restored = vars(math) == math_functions
        with fcc:
            _ = math.sqrt(CountedFloat(4.0))
        if not is_restored or fcc.flop_counts() != FlopCounts(SQRT=1):
            failures.append(depth)
            # later tests must still find the original functions in `math`
            for patch_set in (COUNTING_PATCHES, REPORTING_PATCHES):
                for context in list(patch_set._contexts.values()):
                    patch_set.remove_context(context)

    # --- assert -----------------------
    assert n_errors > 10
    assert failures == []


# ==================================================================================================
#  Interference by a signal handler, another thread or a subclass
# ==================================================================================================
def test_flop_counting_context_stores_its_count_without_calling_an_overridden_flop_counts() -> None:
    """A subclass can change what `flop_counts()` returns without changing what the context stores."""

    # --- arrange ----------------------
    class DoublingContext(FlopCountingContext):
        """This context reports each flop twice."""

        def flop_counts(self) -> FlopCounts:
            """Return 2 times the counts of the context."""
            return super().flop_counts() + super().flop_counts()

    # --- act --------------------------
    with DoublingContext() as fcc:
        _ = CountedFloat(4.0) + 1.0
        fcc.pause()
        fcc.resume()

    # --- assert -----------------------
    assert fcc.flop_counts() == FlopCounts(ADD=2)


@pytest.mark.parametrize(
    ("owner", "method_name"),
    [
        (MathPatchSet, "add_context"),
        (ThreadLocalFlopCounter, "set_verbosity"),
        (ThreadLocalFlopCounter, "flop_counts"),
    ],
)
def test_flop_counting_context_entered_by_a_signal_handler_while_opening(
    monkeypatch: pytest.MonkeyPatch, owner: type, method_name: str
) -> None:
    """A signal handler can enter and leave an instance that is still opening, without closing it."""
    # --- arrange ----------------------
    fcc = FlopCountingContext()

    def enter_and_leave() -> None:
        """Enter the instance that is still opening, and leave it again."""
        with fcc:
            pass

    # --- act --------------------------
    _schedule_after_next_call(monkeypatch, owner, method_name, enter_and_leave)
    with fcc:
        _ = math.sqrt(CountedFloat(4.0)) + 1.0

    # --- assert -----------------------
    assert fcc.flop_counts() == FlopCounts(SQRT=1, ADD=1)


def test_flop_counting_context_resumed_while_its_counts_are_read() -> None:
    """Reading a paused context at the moment that it resumes returns the count from before the pause."""

    # --- arrange ----------------------
    class ResumedWhileReadContext(FlopCountingContext):
        """This context resumes directly after a reader has seen that it is paused."""

        should_resume_at_next_read = False
        _is_active = False

        @property
        def _active(self) -> bool:
            """Resume the context if `should_resume_at_next_read` is set, but return whether it was active before."""
            is_active = self._is_active
            if self.should_resume_at_next_read:
                self.should_resume_at_next_read = False
                self.resume()
            return is_active

        @_active.setter
        def _active(self, value: bool) -> None:
            """Set whether the context is active."""
            self._is_active = value

    # --- act --------------------------
    with ResumedWhileReadContext() as fcc:
        _ = CountedFloat(4.0) + 1.0
        fcc.pause()
        fcc.should_resume_at_next_read = True
        counts = fcc.flop_counts()

    # --- assert -----------------------
    assert not fcc.should_resume_at_next_read
    assert counts == FlopCounts(ADD=1)


def test_pause_flop_counting_refuses_another_thread_while_opening(monkeypatch: pytest.MonkeyPatch) -> None:
    """Another thread that enters the instance while it opens gets an error, and doesn't end the pause."""
    # --- arrange ----------------------
    pause = PauseFlopCounting()
    errors: list[BaseException | None] = []

    def enter_and_leave() -> None:
        """Enter and leave the instance."""
        with pause:
            pass

    # --- act --------------------------
    _schedule_after_next_call(
        monkeypatch, ThreadLocalFlopCounter, "pause", lambda: errors.append(call_in_thread(enter_and_leave))
    )
    with pause:
        is_paused_inside = not THREAD_COUNTER.is_active()

    # --- assert -----------------------
    (error,) = errors
    assert isinstance(error, RuntimeError)
    assert str(error) == context_managers._PAUSE_REENTRY_MESSAGE
    assert is_paused_inside
    assert THREAD_COUNTER.is_active()


def test_pause_flop_counting_notices_that_another_thread_took_over_the_instance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When 2 threads enter the same instance at the same moment, the thread that is left paused gets an error."""
    # --- arrange ----------------------
    pause = PauseFlopCounting()
    found_instance_free, may_continue = threading.Event(), threading.Event()
    main_ident = threading.get_ident()

    def enter_and_leave() -> None:
        """Enter the instance on the other thread, and leave it again."""
        with pause:
            pass

    other_thread = threading.Thread(target=enter_and_leave, daemon=True)

    def get_ident_after_waiting() -> int:
        """Return the calling thread's identifier, but let the other thread wait until `may_continue` is set."""
        if threading.get_ident() != main_ident:
            found_instance_free.set()
            may_continue.wait(timeout=10)
        return threading.get_ident()

    def let_other_thread_finish() -> None:
        """Let the waiting thread continue, and wait for its end."""
        may_continue.set()
        other_thread.join(timeout=10)

    monkeypatch.setattr(context_managers, "threading", SimpleNamespace(get_ident=get_ident_after_waiting))

    # --- act / assert -----------------
    other_thread.start()
    assert found_instance_free.wait(timeout=10)
    _schedule_after_next_call(monkeypatch, ThreadLocalFlopCounter, "pause", let_other_thread_finish)
    try:
        with pytest.raises(RuntimeError, match="PauseFlopCounting"), pause:
            pass
        assert not other_thread.is_alive()
    finally:
        THREAD_COUNTER.resume()
