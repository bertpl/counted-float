"""This module holds the flop counts of each thread, and lets a thread pause its counting.

Each thread has its own state, which is created when the thread first needs it:

- `flop_counts_active` holds the thread's counts.
- `flop_counts_inactive` receives the flops of the thread while its counting is paused. These counts are never
  used.
- `flop_counts` is an alias for the object that receives the thread's flops at this moment.
- `verbosity` is the thread's verbosity level.

The alias points at 1 of 3 objects:

- `flop_counts_active`, normally;
- `flop_counts_inactive`, while the counting is paused;
- a `FlopCountsWithLogging`, while the thread counts at `Verbosity.INFO`. That object logs each flop, and adds
  it to `flop_counts_active`.

Code that counts a flop only uses the alias, so it needs no test for a pause or a verbosity level.

Code that looks at the state has 2 rules to follow, because the alias can point at a `FlopCountsWithLogging`:

- To find out whether the thread is paused, compare the alias with `flop_counts_inactive`, never with
  `flop_counts_active`. `is_active()` and `thread_reporting_level()` do this for all other code.
- To read the counts, read `flop_counts_active`, not the alias.

Counting has to be fast, because it happens at every counted operation. A method call would cost about as much
as the counting itself, so the operators of `CountedFloat` and the replacements of `math` functions write out
these statements:

    try:
        _TLS.flop_counts.ADD += 1
    except AttributeError:  # first counted op on this thread
        _create_thread_state().ADD += 1

The `except` branch creates the state when the thread has none yet, and also counts the flop. Without an
exception, the `try` costs nothing.

At `Verbosity.INFO`, the statement in the `try` also prints a line. If printing raises an AttributeError, for example
because `sys.stderr` was replaced by an object without `flush()`, the `except` branch catches that error too, and
`_create_thread_state` raises it again.

All other code runs rarely, and uses `thread_reporting_level()` or the methods of `THREAD_COUNTER`.

The state is in a `threading.local`, because context variables (`contextvars`) are not separate per thread:
`asyncio.to_thread` passes them on, so 2 threads could change the same counts. And `asyncio` runs each task
with a copy of them, so counts that are created inside a task would be missing outside it.
"""

from __future__ import annotations

import threading

from counted_float._core.models import FlopCounts

from .verbosity import FlopCountsWithLogging, Verbosity

# The alias `_TLS.flop_counts` points at 1 of these types. Both have a field per flop type, so code that
# counts a flop works with either.
CountsTarget = FlopCounts | FlopCountsWithLogging

# This is a plain `threading.local()`, because CPython reads the attributes of a subclass more slowly, and
# every counted flop reads one.
_TLS = threading.local()


def _create_thread_state() -> CountsTarget:
    """Create the state of the calling thread, and return the object that receives its flops.

    Call this function only in an `except AttributeError` block. The function returns the object that receives the
    flops, so that the code that counts a flop can create the state and count the flop in 1 statement.

    A new thread is not paused, and its verbosity level is OFF.

    Raises:
        AttributeError: If the thread already has a state. In that case, the missing state did not cause the error
            that is being handled, so that error is raised again. The cause can be a log line that failed to
            print, for example. Creating a new state would lose the counts.
    """
    if hasattr(_TLS, "flop_counts"):
        raise  # noqa: PLE0704 -- a bare raise re-raises the AttributeError that the callers handle
    _TLS.flop_counts_active = FlopCounts()
    _TLS.flop_counts_inactive = FlopCounts()
    _TLS.verbosity = Verbosity.OFF
    _TLS.flop_counts = ThreadLocalFlopCounter.counts_target_for_verbosity()
    return _TLS.flop_counts


def thread_reporting_level() -> Verbosity:
    """Return the calling thread's reporting level for operations that can't be counted.

    This is the thread's verbosity level, or OFF while the thread is paused: a pause leaves operations out of
    the count on purpose, so there is nothing to report.

    A thread without a state gets OFF, and no state is created for it. The replacements of `math` functions
    call this function on any thread, also on one that never counts.
    """
    level = getattr(_TLS, "verbosity", Verbosity.OFF)
    # A level other than OFF means that the thread has a state, so `_TLS.flop_counts` and
    # `_TLS.flop_counts_inactive` exist: `_TLS.verbosity` is only set when the state is created, or after
    # that.
    if level is Verbosity.OFF or _TLS.flop_counts is _TLS.flop_counts_inactive:
        return Verbosity.OFF
    else:
        return level


class ThreadLocalFlopCounter:
    """A `ThreadLocalFlopCounter` reads and controls the counting of the thread that calls it.

    It holds no state itself, because each method works on `_TLS`. All threads can therefore share
    `THREAD_COUNTER`.

    It has no method that counts a flop, because a method call is too slow for that (see the module
    docstring).
    """

    # --------------------------------------------------------------------------
    #  Pause / Resume / Status API
    # --------------------------------------------------------------------------
    @staticmethod
    def _ensure() -> None:
        """Create the state of the calling thread if it has none yet."""
        try:
            _TLS.flop_counts  # noqa: B018 -- attribute probe: raises AttributeError on first access
        except AttributeError:
            _create_thread_state()

    @staticmethod
    def counts_target_for_verbosity() -> CountsTarget:
        """Return the object that receives the thread's flops while its counting is not paused.

        At `Verbosity.INFO`, this is a new `FlopCountsWithLogging` around the thread's counts. At every other
        level, it is the counts themselves.

        Call this method only when the thread has a state, because it doesn't create one.
        """
        if _TLS.verbosity is not Verbosity.INFO:
            return _TLS.flop_counts_active
        else:
            return FlopCountsWithLogging(_TLS.flop_counts_active)

    def pause(self) -> None:
        """Pause the counting on the calling thread, until `resume()` or `reset()` is called."""
        self._ensure()
        _TLS.flop_counts = _TLS.flop_counts_inactive

    def resume(self) -> None:
        """Continue the counting on the calling thread after `pause()`."""
        self._ensure()
        _TLS.flop_counts = self.counts_target_for_verbosity()

    def reset(self) -> None:
        """Set all counts of the calling thread to 0, and end a pause.

        Don't call this method while a `FlopCountingContext` is counting on this thread. The context computes
        its count from these counts, so its count would be wrong.
        """
        self._ensure()
        _TLS.flop_counts_active.reset()
        _TLS.flop_counts = self.counts_target_for_verbosity()

    def is_active(self) -> bool:
        """Return whether the calling thread is counting, which means that it is not paused."""
        self._ensure()
        return _TLS.flop_counts is not _TLS.flop_counts_inactive

    def flop_counts(self) -> FlopCounts:
        """Return a copy of the calling thread's counts."""
        self._ensure()
        return _TLS.flop_counts_active.copy()  # no other thread changes them, so the copy is consistent

    def total_count(self) -> int:
        """Return the total flop count of the calling thread."""
        self._ensure()
        return _TLS.flop_counts_active.total_count()

    def __getattr__(self, item: str) -> int:
        """Return the calling thread's count of 1 flop type, as in `THREAD_COUNTER.ADD`."""
        if item in FlopCounts.field_names():
            self._ensure()
            return getattr(_TLS.flop_counts_active, item)
        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{item}'")

    # --------------------------------------------------------------------------
    #  Verbosity API
    # --------------------------------------------------------------------------
    def verbosity(self) -> Verbosity:
        """Return the verbosity level of the calling thread."""
        self._ensure()
        return _TLS.verbosity

    def set_verbosity(self, level: Verbosity) -> Verbosity:
        """Set the verbosity level of the calling thread, and return the previous one.

        Args:
            level: The new level of this thread. If the thread is paused, the level takes effect at the end of the
                pause.
        """
        self._ensure()
        previous: Verbosity = _TLS.verbosity
        _TLS.verbosity = level
        if self.is_active():
            _TLS.flop_counts = self.counts_target_for_verbosity()  # resume() does this for a paused thread
        return previous


THREAD_COUNTER = ThreadLocalFlopCounter()
