"""This module reports operations on a `CountedFloat` that can't be counted.

At `Verbosity.ERROR`, the report is an exception. At `WARNING` and `INFO`, it is a line on stderr.
"""

from __future__ import annotations

from .callsite import format_location, locate_call
from .levels import Verbosity
from .output import VerbosityWriter

# This set holds each operation that was reported on stderr, with the line of code that called it, such as
# ("frexp", ("/proj/my_algo.py", 42)). The same operation on another line is reported again, but a line in a
# loop is reported only once. This keeps `Verbosity.WARNING` usable for a whole program.
#
# The set lives as long as the process, and threads share it without a lock. If 2 threads reach the same line
# at the same time, that line can be reported twice.
_reported: set[tuple[str, tuple[str, int]]] = set()


class UncountedOperationError(RuntimeError):
    """This error is raised at `Verbosity.ERROR` by an operation on a `CountedFloat` that can't be counted.

    Attributes:
        operation: Name of the operation, such as `"frexp"`.
        consequence: How the uncounted operation affects the flop count.
        location: Location of the user code that called the operation, as `file.py:42`.
    """

    def __init__(self, operation: str, consequence: str, location: str) -> None:
        """Create the error for 1 call of the operation."""
        # The 3 values are passed to `RuntimeError`, because unpickling an error creates it again from these
        # arguments. `multiprocessing` pickles an error to send it from a worker process to the parent.
        super().__init__(operation, consequence, location)
        self.operation = operation
        self.consequence = consequence
        self.location = location

    def __str__(self) -> str:
        """Return a message with the operation, the location and the consequence."""
        return f"{self.operation} at {self.location} could not be counted: {self.consequence}"


def report_uncounted_operation(level: Verbosity, operation: str, consequence: str) -> None:
    """Report an operation on a `CountedFloat` that can't be counted.

    - At `Verbosity.ERROR`, each call raises an error, so that every test that reaches the operation fails.
    - At `WARNING` and `INFO`, a line is printed, once per line of user code for the whole process.
    - At `OFF`, nothing happens.

    Args:
        level: The level at which the calling thread reports, from `thread_reporting_level()`. The caller
            passes it, because this package can't import `thread_counter`, which imports this package itself.
        operation: Name of the operation, such as `"frexp"`.
        consequence: How the uncounted operation affects the flop count.

    Raises:
        UncountedOperationError: If `level` is ERROR.
    """
    if level is Verbosity.OFF:
        return
    location = locate_call()
    if level is Verbosity.ERROR:
        raise UncountedOperationError(operation, consequence, format_location(location))
    # The location is formatted only for the first report, because formatting is slower than this lookup.
    key = (operation, location)
    if key in _reported:
        return
    _reported.add(key)
    VerbosityWriter.shared().write_uncounted(operation, consequence, format_location(location))
