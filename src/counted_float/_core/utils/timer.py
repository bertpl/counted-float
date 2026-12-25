import time
from types import TracebackType
from typing import Self


class Timer:
    """Class acting as a context manager to measure time elapsed. Elapsed time can be retrieved using t_elapsed()."""

    # --------------------------------------------------------------------------
    #  Constructor
    # --------------------------------------------------------------------------
    def __init__(self) -> None:
        self._start: float | None = None
        self._end: float | None = None

    # --------------------------------------------------------------------------
    #  Context manager
    # --------------------------------------------------------------------------
    def __enter__(self) -> Self:
        self._start = time.perf_counter_ns()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self._end = time.perf_counter_ns()

    # --------------------------------------------------------------------------
    #  Extract results
    # --------------------------------------------------------------------------
    def t_elapsed_nsec(self) -> float:
        if self._start is None:
            raise RuntimeError("Timer has not been started.")

        if self._end is None:
            # timer still running
            return time.perf_counter_ns() - self._start
        else:
            return self._end - self._start

    def t_elapsed_sec(self) -> float:
        return self.t_elapsed_nsec() / 1e9
