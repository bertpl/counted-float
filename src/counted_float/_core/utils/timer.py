"""This module measures elapsed time."""

import time
from types import TracebackType
from typing import Self


class Timer:
    """A `Timer` measures how long its with-block takes.

    A timer can be used again after its block has ended, and then gives the elapsed time of the latest block.
    """

    # --------------------------------------------------------------------------
    #  Constructor
    # --------------------------------------------------------------------------
    def __init__(self) -> None:
        """Create a timer that has not started yet."""
        self._start: float | None = None
        self._end: float | None = None

    # --------------------------------------------------------------------------
    #  Context manager
    # --------------------------------------------------------------------------
    def __enter__(self) -> Self:
        """Start the timer."""
        # While the block runs, `_end` must be None, so that `t_elapsed_nsec` measures up to the current time.
        self._end = None
        self._start = time.perf_counter_ns()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Stop the timer."""
        self._end = time.perf_counter_ns()

    # --------------------------------------------------------------------------
    #  Elapsed time
    # --------------------------------------------------------------------------
    def t_elapsed_nsec(self) -> float:
        """Return the duration of the block in nanoseconds, or the time since its start while the block still runs.

        Raises:
            RuntimeError: If the block has not started.
        """
        if self._start is None:
            raise RuntimeError("Timer has not been started.")

        if self._end is None:
            return time.perf_counter_ns() - self._start
        else:
            return self._end - self._start

    def t_elapsed_sec(self) -> float:
        """Return the duration of the block in seconds, as `t_elapsed_nsec` does in nanoseconds."""
        return self.t_elapsed_nsec() / 1e9
