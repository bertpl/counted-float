"""This module defines the verbosity levels of a counting context."""

from enum import StrEnum


class Verbosity(StrEnum):
    """A `Verbosity` level sets what a counting context reports while it counts.

    - `OFF`, the default, reports nothing, and adds no cost to the counting.
    - `WARNING` prints a line for each operation that can't be counted, once per line of code for the whole
      process. A later context therefore doesn't report the same operation on the same line again.
    - `INFO` also prints 1 or more lines for each operation that is counted, such as 4 lines for `x % 3.0`.
      Each line holds the flop type, the number of flops, the location in the code, and a short explanation
      where the counting rule is not obvious.
    - `ERROR` raises an `UncountedOperationError` at each operation that can't be counted, so that a test
      fails when it reaches one. This level prints nothing, unlike the `ERROR` level of Python's `logging`,
      which prints the messages of severity `ERROR` and higher.

    A thread has 1 level at a time, so `ERROR` can't be combined with `INFO`.
    """

    OFF = "off"
    WARNING = "warning"
    INFO = "info"
    ERROR = "error"
