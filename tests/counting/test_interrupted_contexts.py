"""These tests interrupt a `FlopCountingContext` or `PauseFlopCounting` while it opens or closes.

An interrupt such as Ctrl-C raises an exception at an arbitrary moment. Later counts must still be right.

- The **step tests** raise before every single bytecode step of opening and closing, 1 step per run.
- The **timer tests** raise from a real timer signal, at random moments. Python handles a signal only between
  some of the steps, so they show what a user can meet.

No Python code can protect every step. The functions `_is_unprotected` and `_is_releasing_the_lock` define the
places where an interrupt may leave something behind, and the tests state what that may be.
"""

import ast
import functools
import inspect
import itertools
import math
import random
import signal
import sys
import textwrap
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import CodeType, FrameType, FunctionType

import pytest

import counted_float
from counted_float import CountedFloat, FlopCountingContext, FlopCounts, PauseFlopCounting, Verbosity
from counted_float._core.counting import context_managers, math_originals
from counted_float._core.counting.math_patching import COUNTING_PATCHES, REPORTING_PATCHES, MathPatchSet
from counted_float._core.counting.thread_counter import THREAD_COUNTER

PACKAGE_DIR = str(Path(counted_float.__file__).parent)

# The tests patch only these functions, because more of them add steps but no new kinds of steps.
COUNTED_NAMES = ["sqrt", "erf"]
REPORTED_NAMES = ["ulp", "frexp"]

N_TIMER_INTERRUPTS = 300

# The code and the current line of each active function, from the innermost one outward
Place = list[tuple[CodeType, int]]


class Interrupt(BaseException):
    """The tests raise this in place of a KeyboardInterrupt, which would stop pytest if a test let it escape."""


# ==================================================================================================
#  Places that can't be protected
# ==================================================================================================
def _place_of(frame: FrameType | None) -> Place:
    """Return the place that a frame has reached. The frame itself moves on, so it can't be kept."""
    place = []
    while frame is not None:
        place.append((frame.f_code, frame.f_lineno))
        frame = frame.f_back
    return place


@functools.cache
def _statement_lines(method: Callable, statement: type[ast.stmt]) -> list[int]:
    """Return the line in the source file of each statement of one type in a method."""
    lines, first_line = inspect.getsourcelines(method)
    tree = ast.parse(textwrap.dedent("".join(lines)))
    return [first_line - 1 + node.lineno for node in ast.walk(tree) if isinstance(node, statement)]


def _is_unprotected(place: Place, manager_type: type) -> bool:
    """Whether the interrupt arrived before the `try` of `__exit__`, or at the `return` of `__enter__`.

    The block then stays open: no code in `__exit__` can handle the interrupt yet, or Python never calls
    `__exit__`, because the with-block has not started.
    """
    for code, line in place:
        if code is manager_type.__exit__.__code__:
            return line <= min(_statement_lines(manager_type.__exit__, ast.Try))
        if code is manager_type.__enter__.__code__:
            return line in _statement_lines(manager_type.__enter__, ast.Return)
    return False


def _is_releasing_the_lock(place: Place) -> bool:
    """Whether the interrupt arrived in the `finally` block that releases the lock of a `MathPatchSet`.

    The lock then stays held. A real interrupt can't do that, because Python handles no signal between the
    start of that block and the end of the release.
    """
    code, line = place[0]
    # the inner one of the 2 `try` statements is the content of the `finally` block
    release_line = max(_statement_lines(MathPatchSet._run_locked, ast.Try))
    return code is MathPatchSet._run_locked.__code__ and line >= release_line


# ==================================================================================================
#  Interrupts
# ==================================================================================================
def _interrupt_at_step(step: int, run: Callable[[], None]) -> Place | None:
    """Run a function, and interrupt it before the given bytecode step of this package.

    Returns:
        The place of the interrupt, or None when the function needed fewer steps.
    """
    tool_id = next(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    steps_left = step
    place = None

    def on_instruction(code: CodeType, _offset: int) -> None:
        nonlocal steps_left, place
        if place is None and code.co_filename.startswith(PACKAGE_DIR):
            steps_left -= 1
            if steps_left == 0:
                place = _place_of(sys._getframe(1))
                raise Interrupt

    sys.monitoring.use_tool_id(tool_id, "interrupt tests")
    sys.monitoring.register_callback(tool_id, sys.monitoring.events.INSTRUCTION, on_instruction)
    try:
        sys.monitoring.set_events(tool_id, sys.monitoring.events.INSTRUCTION)
        run()
    except Interrupt:
        pass
    finally:
        sys.monitoring.set_events(tool_id, sys.monitoring.events.NO_EVENTS)
        sys.monitoring.free_tool_id(tool_id)
    return place


def _interrupt_by_timer(delay_sec: float, run: FunctionType) -> Place:
    """Run a function again and again, until a timer signal interrupts it after the given delay."""
    place: Place = []

    def on_signal(_signum: int, frame: FrameType) -> None:
        if not (frame.f_code is run.__code__ or frame.f_code.co_filename.startswith(PACKAGE_DIR)):
            # Try again a moment later. The signal arrived in code of another tool, such as coverage, which
            # must not be interrupted, or in this handler, which can itself run inside such code.
            signal.setitimer(signal.ITIMER_REAL, 1e-5)
            return
        place.extend(_place_of(frame))
        raise Interrupt

    previous_handler = signal.signal(signal.SIGALRM, on_signal)
    try:
        signal.setitimer(signal.ITIMER_REAL, delay_sec)
        while True:
            run()
    except Interrupt:
        pass
    finally:
        signal.signal(signal.SIGALRM, previous_handler)
    return place


# ==================================================================================================
#  State and checks
# ==================================================================================================
@contextmanager
def _separate_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[MathPatchSet]]:
    """Give the contexts new patch sets, and restore `math` and this thread's counter afterwards."""
    patch_sets = [
        MathPatchSet({name: COUNTING_PATCHES.replacements[name] for name in COUNTED_NAMES}),
        MathPatchSet({name: REPORTING_PATCHES.replacements[name] for name in REPORTED_NAMES}),
    ]
    with monkeypatch.context() as patch:
        patch.setattr(context_managers, "COUNTING_PATCHES", patch_sets[0])
        patch.setattr(context_managers, "REPORTING_PATCHES", patch_sets[1])
        for name in COUNTED_NAMES + REPORTED_NAMES:
            # setting the current value makes monkeypatch restore it at the end
            patch.setattr(math, name, getattr(math, name))
            patch.setattr(math_originals, name, getattr(math_originals, name))
        try:
            yield patch_sets
        finally:
            THREAD_COUNTER.set_verbosity(Verbosity.OFF)
            THREAD_COUNTER.resume()


def _current_functions() -> list[Callable]:
    """Return what `math` holds now for the functions that these tests patch."""
    return [getattr(math, name) for name in COUNTED_NAMES + REPORTED_NAMES]


def _is_free(patch_set: MathPatchSet, timeout_sec: float = 0.0) -> bool:
    """Whether another thread can get the lock of a patch set; this thread could also get it while holding it."""
    results = []

    def try_lock() -> None:
        results.append(patch_set._lock.acquire(timeout=timeout_sec))
        if results[0]:
            patch_set._lock.release()

    thread = threading.Thread(target=try_lock)
    thread.start()
    thread.join()
    return results[0]


def _count_in_new_context() -> FlopCounts:
    """Count 1 square root, 1 error function and 1 addition in a new context."""
    with FlopCountingContext() as ctx:
        x = CountedFloat(4.0)
        _ = math.sqrt(x), math.erf(x), x + 1.0
    return ctx.flop_counts()


EXPECTED_IN_NEW_CONTEXT = FlopCounts(SQRT=1, ERF=1, ADD=1)


# ==================================================================================================
#  FlopCountingContext
# ==================================================================================================
def _third_party_sqrt(x: float) -> float:
    return float(x) ** 0.5


@pytest.mark.parametrize(
    ("verbosity", "outer_verbosity", "is_reentered", "sqrt"),
    [
        pytest.param(Verbosity.OFF, None, False, math.sqrt, id="silent"),
        pytest.param(Verbosity.WARNING, None, False, math.sqrt, id="reporting"),
        pytest.param(Verbosity.INFO, None, False, math.sqrt, id="logging"),
        pytest.param(Verbosity.WARNING, None, True, math.sqrt, id="reentered"),
        pytest.param(Verbosity.OFF, None, False, _third_party_sqrt, id="third-party-patch"),
        pytest.param(Verbosity.WARNING, Verbosity.OFF, False, math.sqrt, id="reporting-inside-silent"),
        pytest.param(Verbosity.OFF, Verbosity.WARNING, False, math.sqrt, id="silent-inside-reporting"),
    ],
)
def test_context_interrupted_at_any_step(
    monkeypatch: pytest.MonkeyPatch,
    verbosity: Verbosity,
    outer_verbosity: Verbosity | None,
    is_reentered: bool,
    sqrt: Callable,
):
    """Whatever step is interrupted, no count is too low, and all but the unprotected steps leave nothing open."""
    for step in itertools.count(1):
        with _separate_state(monkeypatch) as patch_sets:
            # --- arrange ----------------------
            math.sqrt = sqrt
            functions_before = _current_functions()
            ctx = FlopCountingContext(verbosity)
            with ctx:
                _ = CountedFloat(2.0) * 3.0  # a later block must keep this count
            outer = None if outer_verbosity is None else FlopCountingContext(outer_verbosity)
            if outer is not None:
                outer.__enter__()
            functions_inside_outer = _current_functions()

            def open_and_close(ctx: FlopCountingContext = ctx) -> None:
                with ctx:
                    if is_reentered:
                        with ctx:
                            pass

            # --- act --------------------------
            place = _interrupt_at_step(step, open_and_close)
            own_counts = ctx.flop_counts()
            functions_after = _current_functions()
            verbosity_after = THREAD_COUNTER.verbosity()

            # --- assert -----------------------
            where = f"step {step}: {place}"
            assert own_counts == FlopCounts(MUL=1), where
            assert THREAD_COUNTER.is_active(), where
            assert _count_in_new_context() == EXPECTED_IN_NEW_CONTEXT, where
            if place is None:
                break
            if not _is_releasing_the_lock(place):
                assert all(_is_free(patch_set) for patch_set in patch_sets), where
            if not _is_unprotected(place, FlopCountingContext):
                assert not ctx.is_active(), where
                assert functions_after == functions_inside_outer, where
                assert verbosity_after is (outer_verbosity or Verbosity.OFF), where
            if outer is not None:
                counts_before = outer.flop_counts()
                _ = math.sqrt(CountedFloat(4.0))
                assert outer.flop_counts() - counts_before == FlopCounts(SQRT=1), where
                outer.__exit__(None, None, None)
            if not _is_unprotected(place, FlopCountingContext):
                assert _current_functions() == functions_before, where

    assert step > 100, "The steps of opening and closing were not counted."


@pytest.fixture
def fast_thread_switches() -> Iterator[None]:
    """Let Python switch between threads after 10 microseconds; at the default of 5 ms, a test mostly waits."""
    default_interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)
    yield
    sys.setswitchinterval(default_interval)


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="needs timer signals, which Windows lacks")
@pytest.mark.usefixtures("fast_thread_switches")
@pytest.mark.parametrize("has_busy_thread", [False, True])
def test_context_interrupted_by_a_timer(monkeypatch: pytest.MonkeyPatch, has_busy_thread: bool):
    """After a real interrupt, counts are right, no lock is held, and `math` is restored once all blocks are closed.

    The busy thread opens contexts of its own the whole time, so that interrupts also arrive while the main
    thread waits for the lock.
    """
    # --- arrange ----------------------
    rng = random.Random(1)
    must_stop = threading.Event()
    wrong_counts_of_thread = []

    def count_until_stopped() -> None:
        while not must_stop.is_set():
            counts = _count_in_new_context()
            if counts != EXPECTED_IN_NEW_CONTEXT:
                wrong_counts_of_thread.append(counts)

    def open_and_close() -> None:
        with ctx:
            pass

    with _separate_state(monkeypatch) as patch_sets:
        functions_before = _current_functions()
        thread = threading.Thread(target=count_until_stopped, daemon=True)
        if has_busy_thread:
            thread.start()

        # --- act / assert -----------------
        try:
            for _ in range(N_TIMER_INTERRUPTS):
                ctx = FlopCountingContext(Verbosity.WARNING)
                place = _interrupt_by_timer(rng.uniform(1e-6, 2e-4), open_and_close)

                assert all(_is_free(patch_set, timeout_sec=10) for patch_set in patch_sets), place
                assert _count_in_new_context() == EXPECTED_IN_NEW_CONTEXT, place
                if _is_unprotected(place, FlopCountingContext):
                    ctx.__exit__(None, None, None)
                assert not ctx.is_active(), place
                assert THREAD_COUNTER.verbosity() is Verbosity.OFF, place
                if not has_busy_thread:
                    assert _current_functions() == functions_before, place
        finally:
            must_stop.set()
        if has_busy_thread:
            thread.join()
        assert wrong_counts_of_thread == []
        assert _current_functions() == functions_before


# ==================================================================================================
#  PauseFlopCounting
# ==================================================================================================
@pytest.mark.parametrize("verbosity", [Verbosity.OFF, Verbosity.INFO])
@pytest.mark.parametrize("is_paused_before", [False, True])
def test_pause_interrupted_at_any_step(monkeypatch: pytest.MonkeyPatch, verbosity: Verbosity, is_paused_before: bool):
    """Whatever step is interrupted, the thread counts again if it did before, except at the unprotected steps."""
    for step in itertools.count(1):
        with _separate_state(monkeypatch), FlopCountingContext(verbosity) as ctx:
            # --- arrange ----------------------
            pause = PauseFlopCounting()
            outer_pause = PauseFlopCounting()
            if is_paused_before:
                outer_pause.__enter__()

            def open_and_close(pause: PauseFlopCounting = pause) -> None:
                with pause:
                    pass

            # --- act --------------------------
            place = _interrupt_at_step(step, open_and_close)
            is_active_after = THREAD_COUNTER.is_active()
            if is_paused_before:
                outer_pause.__exit__(None, None, None)
            _ = math.sqrt(CountedFloat(4.0))

            # --- assert -----------------------
            where = f"step {step}: {place}"
            if place is None:
                break
            if is_paused_before:
                assert not is_active_after, where
                assert ctx.flop_counts() == FlopCounts(SQRT=1), where
            elif not _is_unprotected(place, PauseFlopCounting):
                assert is_active_after, where
                assert ctx.flop_counts() == FlopCounts(SQRT=1), where
            if not _is_unprotected(place, PauseFlopCounting):
                with pause:  # the instance can be used again
                    assert not THREAD_COUNTER.is_active(), where

    assert step > 50, "The steps of opening and closing were not counted."


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="needs timer signals, which Windows lacks")
def test_pause_interrupted_by_a_timer():
    """After a real interrupt, the thread counts again, unless the interrupt arrived at the start of `__exit__`."""
    # --- arrange ----------------------
    rng = random.Random(1)

    def open_and_close() -> None:
        with pause:
            pass

    # --- act / assert -----------------
    for _ in range(N_TIMER_INTERRUPTS):
        pause = PauseFlopCounting()
        place = _interrupt_by_timer(rng.uniform(1e-6, 2e-5), open_and_close)

        if _is_unprotected(place, PauseFlopCounting):
            pause.__exit__(None, None, None)
        assert THREAD_COUNTER.is_active(), place
        assert _count_in_new_context() == EXPECTED_IN_NEW_CONTEXT, place
