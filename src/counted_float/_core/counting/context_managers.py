"""This module defines the 2 context managers that control flop counting.

- `FlopCountingContext` counts the flops of the code inside its with-block.
- `PauseFlopCounting` pauses the counting on the calling thread during its with-block.

Each thread has a counter, which also counts when no context is open (see `thread_counter`). A context
therefore computes its own count as the difference between 2 values of that counter.

An interrupt, such as Ctrl-C, can arrive between any 2 statements. The order of the statements that open and
close a block therefore matters, and the comments there give the reasons.
"""

import threading
from types import TracebackType
from typing import Self

from counted_float._core.models import FlopCounts

from .math_patching import COUNTING_PATCHES, REPORTING_PATCHES
from .thread_counter import THREAD_COUNTER
from .verbosity import Verbosity

_CROSS_THREAD_MESSAGE = (
    "FlopCountingContext is confined to the thread that opened it; open a separate context per thread"
)
_PAUSE_CROSS_THREAD_MESSAGE = (
    "PauseFlopCounting is confined to the thread that entered it; pause each thread separately"
)
_PAUSE_NOT_OPEN_MESSAGE = "cannot exit() a PauseFlopCounting outside its 'with' block"
_PAUSE_REENTRY_MESSAGE = "PauseFlopCounting is already active; use a separate instance per 'with' block"


# ==================================================================================================
#  FlopCountingContext
# ==================================================================================================
class FlopCountingContext:
    """A `FlopCountingContext` counts the flops of the code inside its with-block.

        with FlopCountingContext() as ctx:
            ...
        ctx.flop_counts()

    Only operations on `CountedFloat` values are counted, so the code must use that type for its input values.
    docs/known_limitations.md lists what is not counted.

    - **Pausing:** `pause()` and `resume()` leave a part of the block out of the count.
    - **Nesting:** the count of a context includes the flops of the contexts inside its block. An instance can
      also be entered again inside its own block, which has no effect on its count.
    - **Reuse:** an instance that is opened again after its block has closed adds to its earlier count.
    - **Threads:** a context counts only the flops of the thread that opened it, and other threads can't
      pause, resume or close it. To measure a computation on several threads, open a context in each of them,
      and add up the counts.
    - **Reporting:** with a `verbosity` level, the context reports what it counts, and which operations it notices
      but can't count, or raises an error at such an operation; see `Verbosity`.
    """

    # --------------------------------------------------------------------------
    #  Constructor
    # --------------------------------------------------------------------------
    def __init__(self, verbosity: Verbosity = Verbosity.OFF) -> None:
        """Create a counting context.

        Args:
            verbosity: What the context reports while its with-block is open. The level applies to the whole
                thread. A context that is opened inside the block therefore replaces this level with its own,
                even with `Verbosity.OFF`, until that context closes.

                A string such as "error" is accepted too, and selects the level that has this value.

        Raises:
            ValueError: If `verbosity` is neither a level nor the value of a level.
        """
        # `_verbosity` is the level of this context. `_replaced_verbosity` is the thread's level from before
        # the block, which closing the block restores.
        #
        # Convert a string to its level, because the levels are compared by identity.
        self._verbosity: Verbosity = Verbosity(verbosity)
        self._replaced_verbosity: Verbosity = Verbosity.OFF

        # This flag tells whether the thread's flops count for this context now. They do from the start of the
        # block to its end, except between `pause()` and `resume()`.
        self._active: bool = False

        # This is the number of open with-blocks of this instance. Only the outermost block starts and stops
        # the counting, so entering the instance again inside its own block doesn't interrupt the count.
        self._depth: int = 0

        # This is the identifier of the thread that opened the outermost with-block, or None while no block is
        # open. After the block has closed, another thread can open the instance.
        self._owner_ident: int | None = None

        # The count of this context is:
        # - while active: the thread's counter minus the start snapshot. Activating computes that snapshot as
        #   the thread's counter minus the subtotal, so the difference includes the earlier count.
        # - otherwise: the subtotal
        #
        # Pausing and resuming clear neither the snapshot nor the subtotal. Clearing one of them could give a wrong
        # count to another thread or a signal handler that reads or resumes this context at that moment.
        #
        # For the same reason, `_activate` stores the new snapshot, and `_deactivate` the new subtotal, before they
        # change `_active`, which decides which of the 2 is in use.
        self._cnt_subtotal: FlopCounts = FlopCounts()
        self._cnt_start_snapshot: FlopCounts = FlopCounts()

    # --------------------------------------------------------------------------
    #  Properties
    # --------------------------------------------------------------------------
    def is_active(self) -> bool:
        """Return whether this context is counting: its with-block is open, and `pause()` has not paused it.

        A `PauseFlopCounting` block pauses the thread, not the context, so it doesn't change the result.
        """
        return self._active

    def flop_counts(self) -> FlopCounts:
        """Return the flop counts of this context so far.

        Raises:
            RuntimeError: If this context is counting on another thread than the calling one.
        """
        if self._active:
            # This count comes from the counter of the calling thread, so the calling thread must be the one
            # that opened the context. The subtotal belongs to the context itself, so any thread can read it.
            self._require_owner_thread()
            return THREAD_COUNTER.flop_counts() - self._cnt_start_snapshot
        else:
            return self._cnt_subtotal.copy()

    # --------------------------------------------------------------------------
    #  Pause/Resume
    # --------------------------------------------------------------------------
    def pause(self) -> None:
        """Stop counting for this context until `resume()` is called; other contexts are not paused.

        The reports of the `verbosity` level continue, because that level applies to the whole thread. A
        `PauseFlopCounting` block stops them too.

        Raises:
            RuntimeError: If this context has no open with-block, or if another thread opened it.
        """
        self._require_open("pause")
        self._require_owner_thread()
        self._deactivate()

    def resume(self) -> None:
        """Continue counting for this context after `pause()`.

        Raises:
            RuntimeError: If this context has no open with-block, or if another thread opened it.
        """
        self._require_open("resume")
        self._require_owner_thread()
        self._activate()

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    def _require_open(self, action: str) -> None:
        """Raise a RuntimeError if this context has no open with-block.

        Outside the block, `math` can hold the original functions, so resuming there would count the operators
        but not the `math` functions.

        Calling `__exit__` outside the block would set the thread's verbosity to a level from before this
        context opened, which could stop the reporting of another context that is still open.

        Args:
            action: Name of the attempted operation, for the error message.
        """
        if self._depth == 0:
            raise RuntimeError(f"cannot {action}() a FlopCountingContext outside its 'with' block")

    def _require_owner_thread(self) -> None:
        """Raise a RuntimeError if another thread opened this context.

        Without this check, the operation would silently read or pause the counter of the calling thread.
        """
        if self._owner_ident is not None and threading.get_ident() != self._owner_ident:
            raise RuntimeError(_CROSS_THREAD_MESSAGE)

    def _open(self) -> None:
        """Start counting on the calling thread, for the outermost with-block of this instance.

        `math` stays patched until the block closes, also while this context is paused. Otherwise, `math`
        functions would return plain floats during a pause, and later operations on these floats would not be
        counted.
        """
        self._owner_ident = threading.get_ident()
        # Set the depth before the other steps. A signal handler that enters this instance during these steps
        # then opens a nested block. Otherwise, the handler would open the outermost block, and closing that block
        # would undo these steps.
        self._depth = 1
        # `_close` makes this call too. It changes nothing here, but if too few stack frames are left for it, it
        # raises the RecursionError before `math` is patched.
        THREAD_COUNTER.set_verbosity(self._replaced_verbosity)
        COUNTING_PATCHES.add_context(self)
        if self._starts_reporting():
            # these replacements report the `math` calls that can't be counted, so they are needed
            # only while a thread reports
            REPORTING_PATCHES.add_context(self)
        THREAD_COUNTER.set_verbosity(self._verbosity)
        self._activate()

    def _close(self) -> None:
        """Undo the steps of `_open` that have run.

        Running a step twice is harmless, so calling this method again completes a call that was interrupted.
        """
        self._deactivate()
        THREAD_COUNTER.set_verbosity(self._replaced_verbosity)
        if self._starts_reporting():
            REPORTING_PATCHES.remove_context(self)
        COUNTING_PATCHES.remove_context(self)
        self._depth = 0
        self._owner_ident = None

    def _starts_reporting(self) -> bool:
        """Return whether this context changes its thread from `Verbosity.OFF` to a level that reports.

        `_open` and `_close` both call this method, and get the same answer, because the 2 levels don't change
        while the block is open.
        """
        return self._replaced_verbosity is Verbosity.OFF and self._verbosity is not Verbosity.OFF

    def _activate(self) -> None:
        """Start counting the thread's flops for this context, on top of its earlier count."""
        if not self._active:
            self._cnt_start_snapshot = THREAD_COUNTER.flop_counts() - self._cnt_subtotal
            self._active = True

    def _deactivate(self) -> None:
        """Stop counting the thread's flops for this context, and store its count so far."""
        if self._active:
            # Don't call `self.flop_counts()` here, for 2 reasons:
            # - Closing would need 1 stack frame more than opening. A context could then open just below the
            #   recursion limit and fail to close, and `math` would stay patched.
            # - A subclass can override that method, and its result would be stored as the count.
            self._cnt_subtotal = THREAD_COUNTER.flop_counts() - self._cnt_start_snapshot
            self._active = False

    # --------------------------------------------------------------------------
    #  Context manager interface
    # --------------------------------------------------------------------------
    def __enter__(self) -> Self:
        """Open a with-block of this instance; opening the outermost one starts the counting."""
        if self._depth == 0:
            # Save the thread's verbosity level before anything changes, because `_close` restores it. Only the
            # outermost with-block does this: a nested block of this instance would save this context's own level.
            self._replaced_verbosity = THREAD_COUNTER.verbosity()
            try:
                self._open()
            except BaseException:
                # Python doesn't call __exit__ when __enter__ raises, for example at Ctrl-C
                try:
                    self._close()
                finally:
                    # Reset these fields even if `_close` fails, for example at a second Ctrl-C. Otherwise, the next
                    # block of this instance would count as a nested one, and count nothing.
                    self._depth = 0
                    self._owner_ident = None
                raise
        else:
            self._require_owner_thread()  # another thread can't enter an open instance
            self._depth += 1
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Close a with-block of this instance; closing the outermost one stops the counting.

        An interrupt that arrives before the `try` statement leaves the block open, because no code here
        can handle it yet. `math` then stays patched, and this instance keeps counting, unless it is paused.
        """
        self._require_open("exit")
        self._require_owner_thread()
        if self._depth > 1:
            self._depth -= 1
        else:
            try:
                self._close()
            except BaseException:
                self._close()  # complete the interrupted closing, and then raise the interrupt again
                raise


# ==================================================================================================
#  PauseFlopCounting
# ==================================================================================================
class PauseFlopCounting:
    """A `PauseFlopCounting` pauses flop counting on the calling thread during its with-block.

    The pause applies to all contexts of the thread. It doesn't change the type of any result, so that later
    operations on a `CountedFloat` result are counted.

    When the block closes, the thread goes back to its state from before the block. If the thread was paused
    already, it stays paused.

    An instance has at most 1 open block, because it can store only 1 earlier state. Use a separate instance
    for a nested block:

        with PauseFlopCounting():
            with PauseFlopCounting():
                ...

    - Entering an instance again inside its own block raises a RuntimeError. After the block has closed, the
      instance can be used again.
    - Closing the block from another thread raises a RuntimeError too, because it would resume the counter of
      that thread.
    """

    def __init__(self) -> None:
        """Create a pause that has not started yet."""
        # This flag tells whether the thread was counting before the block; closing the block restores that
        # state.
        self._was_active: bool = False

        # This is the identifier of the thread that entered the block, or None while no block is open.
        self._owner_ident: int | None = None

    def __enter__(self) -> Self:
        """Pause counting on the calling thread, and remember whether it was active."""
        if self._owner_ident is not None:
            # Entering again would overwrite the state that the open block has to restore. This check runs
            # before anything changes, so the stored state is still right if the caller catches the error.
            raise RuntimeError(_PAUSE_REENTRY_MESSAGE)
        try:
            # Set the owner first, so that another thread that enters this instance from now on gets an error.
            self._owner_ident = threading.get_ident()
            self._open()
            # Python raises a pending interrupt at the end of a call to a C function, such as get_ident().
            # This call comes last, so that an interrupt that arrived during pause() is raised inside this `try`.
            # Otherwise it could be raised at the start of __exit__, where nothing can handle it.
            #
            # Don't store the result in `_owner_ident`: another thread that entered this instance at the same moment
            # may have stored its own identifier there, and __exit__ must raise an error in that case.
            threading.get_ident()
        except BaseException:
            # Python doesn't call __exit__ when __enter__ raises, for example at Ctrl-C
            try:
                self._close()
            finally:
                # Reset these fields even if `_close` fails, for example at a second Ctrl-C. Otherwise, this
                # instance could never be entered again.
                self._was_active = False
                self._owner_ident = None
            raise
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Close the block; only the thread that entered it may do so.

        An interrupt that arrives before the `try` statement leaves the thread paused, because no code here
        can handle it yet.

        Raises:
            RuntimeError: If no block is open, or if another thread was the last to enter this instance.
        """
        try:
            if self._owner_ident is None:
                raise RuntimeError(_PAUSE_NOT_OPEN_MESSAGE)
            if threading.get_ident() != self._owner_ident:
                raise RuntimeError(_PAUSE_CROSS_THREAD_MESSAGE)
            self._close()
        except BaseException:
            # complete an interrupted closing, but only on the thread that opened the block: any other
            # thread must change nothing
            if threading.get_ident() == self._owner_ident:
                self._close()
            raise

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    def _open(self) -> None:
        """Remember whether the thread is counting, and pause it.

        These steps are a method because opening a block must need as many stack frames as closing it. Otherwise,
        a block could open just below the recursion limit and then fail to close, and the thread would stay
        paused after the RecursionError.
        """
        self._was_active = THREAD_COUNTER.is_active()
        if self._was_active:
            # `_close` makes this call too. It changes nothing here, but if too few stack frames are left for it,
            # it raises the RecursionError before the thread is paused.
            THREAD_COUNTER.resume()
        THREAD_COUNTER.pause()

    def _close(self) -> None:
        """Restore the thread counter's state from before the block.

        Running a step twice is harmless, so calling this method again completes a call that was interrupted.
        """
        if self._was_active:
            THREAD_COUNTER.resume()
        self._was_active = False
        self._owner_ident = None
