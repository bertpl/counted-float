"""This module defines the object that receives the flops of a thread at `Verbosity.INFO`, and logs them."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .callsite import format_location, locate_call
from .output import VerbosityWriter

if TYPE_CHECKING:
    from counted_float._core.models import FlopCounts


# ==================================================================================================
#  FlopCountsWithLogging
# ==================================================================================================
class FlopCountsWithLogging:
    """A `FlopCountsWithLogging` adds each flop to the wrapped counts, and prints a line about the flop.

    While a thread counts at `Verbosity.INFO`, its flops go to this object, not directly to its `FlopCounts`
    (see `thread_counter`). Both have a field per flop type, so the code that counts a flop runs the same
    statement, such as `counts.ADD += 1`, at every level.

    That code therefore needs no test of the level, which would slow down the counting when nothing is logged.
    """

    __slots__ = ("_counts", "_pending_rationale", "_writer")

    # --------------------------------------------------------------------------
    #  Constructor
    # --------------------------------------------------------------------------
    def __init__(self, counts: FlopCounts) -> None:
        """Wrap the given counts.

        Args:
            counts: The counts of the thread, which receive all flops.
        """
        self._counts = counts
        self._writer = VerbosityWriter.shared()
        self._pending_rationale = ""

    # --------------------------------------------------------------------------
    #  Explanations and count fields
    # --------------------------------------------------------------------------
    def note(self, rationale: str) -> None:
        """Set the explanation that is printed with the next flop.

        Args:
            rationale: Short explanation of the rule that decides which flop is counted. Pass a constant
                string, because `FlopCounts.note` is called with the same text when nothing is printed, and
                formatting would slow that down.
        """
        self._pending_rationale = rationale

    def __getattr__(self, name: str) -> int:
        """Return a field of the wrapped counts.

        Python calls this method only for names that this object doesn't have itself. A wrong name raises an
        AttributeError, as on the wrapped counts.
        """
        return getattr(self._counts, name)

    def __setattr__(self, name: str, value: Any) -> None:  # noqa: ANN401 -- the name decides the type
        """Set a field of the wrapped counts, and print by how much it increased.

        A statement such as `counts.ADD += 1` reads the field through `__getattr__`, and then calls this
        method.

        Args:
            name: Name of the field. A name that starts with an underscore is an attribute of this object
                itself, and is set without printing anything.
            value: The new value.
        """
        if name.startswith("_"):
            object.__setattr__(self, name, value)
            return
        counts = self._counts
        increment = value - getattr(counts, name)
        setattr(counts, name, value)
        rationale, self._pending_rationale = self._pending_rationale, ""
        self._writer.write_flop(name, increment, rationale, format_location(locate_call()))
