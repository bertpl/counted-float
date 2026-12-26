"""These tests raise an interrupt, or run a signal handler, while a counting context or a pause opens or closes.

An interrupt such as Ctrl-C raises an exception at an arbitrary moment. Counts in later contexts must still be
right.

- The **step tests** raise before every single bytecode step of opening and closing, 1 step per run.
- The **timer tests** raise from a real timer signal, at random moments. Python handles a signal only between
  some of the steps, so these tests interrupt only where a real Ctrl-C can.
- The **handler test** raises nothing. It runs a signal handler that uses counting contexts itself, before every
  single bytecode step of opening a context, counting in it, reading its counts and closing it.

No Python code can protect every step. The functions `_is_unprotected` and `_is_releasing_the_lock` define the
places where an interrupt may leave a block open or a lock held.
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
import time
import traceback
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

# The tests patch only these functions, because patching more functions would make the tests slower without
# testing any other code.
COUNTED_NAMES = ["sqrt", "erf"]
REPORTED_NAMES = ["ulp", "frexp"]

N_TIMER_INTERRUPTS = 300

# A call stack holds the code and the current line of each active function, from the innermost one outward. The
# lines are copied, because the line number of a frame changes as the frame runs on.
CallStack = list[tuple[CodeType, int]]


class Interrupt(BaseException):
    """The tests raise this in place of a KeyboardInterrupt, which would stop pytest if a test let it escape."""


# ==================================================================================================
#  Places that can't be protected
# ==================================================================================================
@functools.cache
def _statement_line_numbers(method: Callable, statement: type[ast.stmt]) -> list[int]:
    """Return the line number in the source file of each statement of one type in a method."""
    lines, first_line_number = inspect.getsourcelines(method)
    tree = ast.parse(textwrap.dedent("".join(lines)))
    return [first_line_number - 1 + node.lineno for node in ast.walk(tree) if isinstance(node, statement)]


def _is_unprotected(call_stack: CallStack, manager_type: type) -> bool:
    """Return whether the interrupt arrived before the `try` of `__exit__`, or at the `return` of `__enter__`.

    The block then stays open, and a context keeps counting: no code in `__exit__` can handle the interrupt
    yet, or Python never calls `__exit__`, because the with-block has not started.
    """
    for code, line in call_stack:
        if code is manager_type.__exit__.__code__:
            return line <= min(_statement_line_numbers(manager_type.__exit__, ast.Try))
        if code is manager_type.__enter__.__code__:
            return line in _statement_line_numbers(manager_type.__enter__, ast.Return)
    return False


def _is_releasing_the_lock(call_stack: CallStack) -> bool:
    """Return whether the interrupt arrived in the `finally` block that releases the lock of a `MathPatchSet`.

    The lock then stays held. A real interrupt can't do that, because Python handles no signal between the
    start of that block and the end of the release.
    """
    code, line = call_stack[0]
    # the inner one of the 2 `try` statements is the content of the `finally` block
    release_line = max(_statement_line_numbers(MathPatchSet._acquire_lock_and_run, ast.Try))
    return code is MathPatchSet._acquire_lock_and_run.__code__ and line >= release_line


# ==================================================================================================
#  Interrupts
# ==================================================================================================
def _raise_interrupt() -> None:
    """Handle a signal in the way that Python handles Ctrl-C."""
    raise Interrupt


def _run_and_call_handler_at_step(
    step: int, function_to_run: Callable[[], None], signal_handler: Callable[[], None] = _raise_interrupt
) -> CallStack | None:
    """Run a function, and call a signal handler before the given bytecode step of this package.

    Args:
        signal_handler: By default, it raises an `Interrupt`. This function catches that exception, and fails the
            test if the exception doesn't get out of `function_to_run`.

    Returns:
        The call stack at the call of the signal handler, or None when the function needed fewer steps.
    """
    tool_id = next(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    steps_left = step
    call_stack = None

    def on_instruction(code: CodeType, _offset: int) -> None:
        nonlocal steps_left, call_stack
        if call_stack is None and code.co_filename.startswith(PACKAGE_DIR):
            steps_left -= 1
            if steps_left == 0:
                call_stack = [(frame.f_code, line) for frame, line in traceback.walk_stack(sys._getframe(1))]
                signal_handler()

    sys.monitoring.use_tool_id(tool_id, "interrupt tests")
    sys.monitoring.register_callback(tool_id, sys.monitoring.events.INSTRUCTION, on_instruction)
    try:
        sys.monitoring.set_events(tool_id, sys.monitoring.events.INSTRUCTION)
        function_to_run()
        if call_stack is not None and signal_handler is _raise_interrupt:
            pytest.fail("The interrupt was swallowed.")
    except Interrupt:
        pass
    finally:
        sys.monitoring.set_events(tool_id, sys.monitoring.events.NO_EVENTS)
        sys.monitoring.free_tool_id(tool_id)
    return call_stack


@pytest.fixture
def restore_signal_handler() -> Iterator[None]:
    """Restore the handler of timer signals after a test, once no signal can arrive anymore.

    The default handler ends the process, and a signal can still arrive just after its timer was stopped.
    """
    previous_handler = signal.getsignal(signal.SIGALRM)
    yield
    time.sleep(0.05)
    signal.signal(signal.SIGALRM, previous_handler)


def _interrupt_by_timer(delay_sec: float, function_to_interrupt: FunctionType) -> CallStack:
    """Run a function again and again, until a timer signal interrupts it after the given delay.

    A test that calls this function needs the fixture `restore_signal_handler`.
    """
    call_stack: CallStack = []

    def on_signal(_signum: int, frame: FrameType) -> None:
        # Only the first signal that arrives in the code under test interrupts it. Later signals are ignored,
        # and so are signals that arrive in code of another tool, such as coverage, which must not be
        # interrupted.
        is_code_under_test = frame.f_code is function_to_interrupt.__code__ or frame.f_code.co_filename.startswith(
            PACKAGE_DIR
        )
        if is_code_under_test and not call_stack:
            call_stack.extend((active.f_code, line) for active, line in traceback.walk_stack(frame))
            raise Interrupt

    signal.signal(signal.SIGALRM, on_signal)
    try:
        # the signal repeats, because the first one can arrive in code that must not be interrupted
        signal.setitimer(signal.ITIMER_REAL, delay_sec, 1e-4)
        while not call_stack:
            function_to_interrupt()
        pytest.fail("The interrupt was swallowed.")
    except Interrupt:
        pass
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    return call_stack


# ==================================================================================================
#  State and checks
# ==================================================================================================
@contextmanager
def _isolated_counting_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[MathPatchSet]]:
    """Give the contexts new patch sets, and restore `math` and this thread's counter afterward."""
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


def _release_lock_if_held(patch_set: MathPatchSet) -> bool:
    """Release the lock of a patch set if this thread still holds it, and return whether it did.

    Acquiring the lock would show nothing, because an RLock lets its holder acquire it again.
    """
    try:
        patch_set._lock.release()
    except RuntimeError:  # an RLock raises this error when the thread doesn't hold it
        return False
    else:
        return True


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
    """Stand in for the patch of another package, which computes a square root."""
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
    """Whatever step is interrupted, later contexts count right, and only an unprotected step leaves the block open."""
    for step in itertools.count(1):
        with _isolated_counting_state(monkeypatch) as patch_sets:
            # --- arrange --------------
            math.sqrt = sqrt
            functions_before = vars(math).copy()
            ctx = FlopCountingContext(verbosity)
            with ctx:
                _ = CountedFloat(2.0) * 3.0  # a later block must keep this count
            outer = None if outer_verbosity is None else FlopCountingContext(outer_verbosity)
            if outer is not None:
                outer.__enter__()
            functions_inside_outer = vars(math).copy()

            def open_and_close(ctx: FlopCountingContext = ctx) -> None:
                with ctx:
                    if is_reentered:
                        with ctx:
                            pass

            # --- act ------------------
            call_stack = _run_and_call_handler_at_step(step, open_and_close)
            own_counts = ctx.flop_counts()
            functions_after = vars(math).copy()
            verbosity_after = THREAD_COUNTER.verbosity()

            # --- assert ---------------
            where = f"step {step}: {call_stack}"
            assert own_counts == FlopCounts(MUL=1), where
            assert THREAD_COUNTER.is_active(), where
            assert _count_in_new_context() == EXPECTED_IN_NEW_CONTEXT, where
            if call_stack is None:
                break
            if not _is_releasing_the_lock(call_stack):
                assert not any(_release_lock_if_held(patch_set) for patch_set in patch_sets), where
            if not _is_unprotected(call_stack, FlopCountingContext):
                assert not ctx.is_active(), where
                assert functions_after == functions_inside_outer, where
                assert verbosity_after is (outer_verbosity or Verbosity.OFF), where
            if outer is not None:
                counts_before = outer.flop_counts()
                _ = math.sqrt(CountedFloat(4.0))
                assert outer.flop_counts() - counts_before == FlopCounts(SQRT=1), where
                outer.__exit__(None, None, None)
            if not _is_unprotected(call_stack, FlopCountingContext):
                assert vars(math) == functions_before, where

    assert step > 100, "The steps of opening and closing were not counted."


@pytest.fixture
def fast_thread_switches() -> Iterator[None]:
    """Let Python switch between threads much sooner than by default.

    A test with a busy thread would otherwise spend most of its time waiting for its turn to run.
    """
    default_interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)
    yield
    sys.setswitchinterval(default_interval)


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="needs timer signals, which Windows lacks")
@pytest.mark.usefixtures("restore_signal_handler", "fast_thread_switches")
@pytest.mark.parametrize("has_busy_thread", [False, True])
def test_context_interrupted_by_a_timer(monkeypatch: pytest.MonkeyPatch, has_busy_thread: bool):
    """After an interrupt, new contexts count right, no lock is held, and closing all blocks restores `math`."""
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

    with _isolated_counting_state(monkeypatch) as patch_sets:
        functions_before = vars(math).copy()
        # this thread opens contexts the whole time, so that interrupts also arrive while the main thread
        # waits for the lock
        thread = threading.Thread(target=count_until_stopped, daemon=True)
        if has_busy_thread:
            thread.start()

        # --- act / assert -------------
        try:
            for _ in range(N_TIMER_INTERRUPTS):
                ctx = FlopCountingContext(Verbosity.WARNING)
                call_stack = _interrupt_by_timer(rng.uniform(1e-6, 2e-4), open_and_close)

                assert _count_in_new_context() == EXPECTED_IN_NEW_CONTEXT, call_stack
                if _is_unprotected(call_stack, FlopCountingContext):
                    ctx.__exit__(None, None, None)
                assert not ctx.is_active(), call_stack
                assert THREAD_COUNTER.verbosity() is Verbosity.OFF, call_stack
                if not has_busy_thread:
                    assert not any(_release_lock_if_held(patch_set) for patch_set in patch_sets), call_stack
                    assert vars(math) == functions_before, call_stack
        finally:
            must_stop.set()
        if has_busy_thread:
            thread.join(timeout=10)
            assert not thread.is_alive(), "The busy thread still waits for a lock."
        assert wrong_counts_of_thread == []
        assert vars(math) == functions_before


def _enter_and_leave(ctx: FlopCountingContext) -> None:
    """Enter the interrupted context itself, and leave it again."""
    with ctx:
        pass


def _open_and_close_another_context(_ctx: FlopCountingContext) -> None:
    """Open and close a context that belongs to the signal handler."""
    with FlopCountingContext(Verbosity.WARNING):
        pass


def _pause_and_resume(ctx: FlopCountingContext) -> None:
    """Pause and resume the interrupted context, if it is counting."""
    if ctx.is_active():
        ctx.pause()
        ctx.resume()


@pytest.mark.parametrize("signal_handler", [_enter_and_leave, _open_and_close_another_context, _pause_and_resume])
def test_context_used_by_a_signal_handler_at_any_step(
    monkeypatch: pytest.MonkeyPatch, signal_handler: Callable[[FlopCountingContext], None]
) -> None:
    """Whatever step the signal handler runs at, the context counts right, and `math` is restored at the end."""
    for step in itertools.count(1):
        with _isolated_counting_state(monkeypatch):
            # --- arrange --------------
            functions_before = vars(math).copy()
            ctx = FlopCountingContext(Verbosity.WARNING)
            counts_inside = []

            def open_count_and_close(
                ctx: FlopCountingContext = ctx, counts_inside: list[FlopCounts] = counts_inside
            ) -> None:
                """Count flops in the context, and read its counts before the last operation."""
                with ctx:
                    x = CountedFloat(4.0)
                    _ = math.sqrt(x), math.erf(x)
                    counts_inside.append(ctx.flop_counts())
                    _ = x + 1.0

            # --- act ------------------
            call_stack = _run_and_call_handler_at_step(
                step, open_count_and_close, functools.partial(signal_handler, ctx)
            )

            # --- assert ---------------
            where = f"step {step}: {call_stack}"
            assert counts_inside == [FlopCounts(SQRT=1, ERF=1)], where
            assert ctx.flop_counts() == EXPECTED_IN_NEW_CONTEXT, where
            assert not ctx.is_active(), where
            assert THREAD_COUNTER.verbosity() is Verbosity.OFF, where
            assert vars(math) == functions_before, where
            if call_stack is None:
                break

    assert step > 100, "The steps of opening and closing were not counted."


# ==================================================================================================
#  PauseFlopCounting
# ==================================================================================================
@pytest.mark.parametrize("verbosity", [Verbosity.OFF, Verbosity.INFO])
@pytest.mark.parametrize("is_paused_before", [False, True])
def test_pause_interrupted_at_any_step(monkeypatch: pytest.MonkeyPatch, verbosity: Verbosity, is_paused_before: bool):
    """Whatever step is interrupted, the thread counts again if it counted before the pause.

    Only an unprotected step can leave the thread paused.
    """
    for step in itertools.count(1):
        with _isolated_counting_state(monkeypatch), FlopCountingContext(verbosity) as ctx:
            # --- arrange --------------
            pause = PauseFlopCounting()
            outer_pause = PauseFlopCounting()
            if is_paused_before:
                outer_pause.__enter__()

            def open_and_close(pause: PauseFlopCounting = pause) -> None:
                with pause:
                    pass

            # --- act ------------------
            call_stack = _run_and_call_handler_at_step(step, open_and_close)
            is_active_after = THREAD_COUNTER.is_active()
            if is_paused_before:
                outer_pause.__exit__(None, None, None)
            _ = math.sqrt(CountedFloat(4.0))

            # --- assert ---------------
            where = f"step {step}: {call_stack}"
            if call_stack is None:
                break
            if is_paused_before:
                assert not is_active_after, where
                assert ctx.flop_counts() == FlopCounts(SQRT=1), where
            elif not _is_unprotected(call_stack, PauseFlopCounting):
                assert is_active_after, where
                assert ctx.flop_counts() == FlopCounts(SQRT=1), where
            if not _is_unprotected(call_stack, PauseFlopCounting):
                with pause:  # the instance can be used again
                    assert not THREAD_COUNTER.is_active(), where

    assert step > 50, "The steps of opening and closing were not counted."


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="needs timer signals, which Windows lacks")
@pytest.mark.usefixtures("restore_signal_handler")
def test_pause_interrupted_by_a_timer():
    """After a real interrupt, the thread counts again; a pause that the interrupt left open is closed first."""
    # --- arrange ----------------------
    rng = random.Random(1)

    def open_and_close() -> None:
        with pause:
            pass

    # --- act / assert -----------------
    for _ in range(N_TIMER_INTERRUPTS):
        pause = PauseFlopCounting()
        call_stack = _interrupt_by_timer(rng.uniform(1e-6, 2e-5), open_and_close)

        if _is_unprotected(call_stack, PauseFlopCounting):
            pause.__exit__(None, None, None)
        assert THREAD_COUNTER.is_active(), call_stack
        assert _count_in_new_context() == EXPECTED_IN_NEW_CONTEXT, call_stack
