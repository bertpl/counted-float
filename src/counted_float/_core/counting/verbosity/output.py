"""This module prints the output of the verbosity levels to stderr."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from rich.console import Console

# ==================================================================================================
#  Column widths
# ==================================================================================================
# The columns have a fixed width, so that the lines are easy to compare. Each one is wide enough for its usual
# texts: the count column fits a `+` and 4 digits, and the other columns fit most of their names and
# explanations.
#
# The location comes last, and has no fixed width. A text that is longer than its column moves the rest of the
# line to the right, because cutting it off would lose information.
_LEVEL_WIDTH = 4
_OPERATION_WIDTH = 10
_COUNT_WIDTH = 5
_RATIONALE_WIDTH = 40


# ==================================================================================================
#  VerbosityWriter
# ==================================================================================================
class VerbosityWriter:
    """A `VerbosityWriter` prints a line to stderr for each event that is reported.

    It prints with rich, which leaves out the colors when `NO_COLOR` is set, or when stderr is not a terminal.
    The colors therefore carry no information of their own.
    """

    # This dict holds the one writer per process, so that rich's own output lock keeps the lines logged by
    # concurrently counting threads from interleaving mid-line. It is a dict, because `setdefault` lets
    # `shared` store a writer without a lock, and still give every thread the same one.
    _shared_writer_dict: ClassVar[dict[str, VerbosityWriter]] = {}

    # --------------------------------------------------------------------------
    #  Constructor
    # --------------------------------------------------------------------------
    def __init__(self) -> None:
        """Create a writer; use `shared()` to get the one that all threads use."""
        # rich is imported here, because `import counted_float` loads this module, and must stay fast for
        # users who never ask for output.
        from rich.console import Console

        # `soft_wrap` keeps rich from wrapping the lines, or cutting them off, at the width of the terminal.
        self._console: Console = Console(stderr=True, highlight=False, soft_wrap=True)

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def write_flop(self, flop_type: str, count: int, rationale: str, location: str) -> None:
        """Print a line about counted flops.

        Args:
            flop_type: Name of the flop type.
            count: Number of flops that 1 statement counted.
            rationale: Short explanation of the counting rule, or an empty string if the rule is obvious.
            location: Location of the user code, as `file.py:42`.
        """
        self._write(("INFO", "dim cyan"), flop_type, f"+{count}", rationale, location)

    def write_uncounted(self, operation: str, consequence: str, location: str) -> None:
        """Print a line about an operation that can't be counted, with an empty count.

        Args:
            operation: Name of the operation.
            consequence: How the uncounted operation affects the flop count.
            location: Location of the user code, as `file.py:42`.
        """
        # only lines that report a problem are yellow
        self._write(("WARN", "yellow"), operation, "", consequence, location)

    def _write(self, level: tuple[str, str], operation: str, count: str, rationale: str, location: str) -> None:
        """Print 1 line in columns.

        Args:
            level: The level tag, and its style.
            operation: The flop type, or the operation that can't be counted.
            count: The number of flops as text, or an empty string if nothing was counted.
            rationale: The explanation, or an empty string.
            location: Location of the user code, as `file.py:42`.
        """
        from rich.text import Text

        level_tag, level_style = level
        self._console.print(
            Text.assemble(
                (f"{level_tag:<{_LEVEL_WIDTH}}", level_style),
                "  ",
                # the operation is bold, because readers look for it first
                (f"{operation:<{_OPERATION_WIDTH}}", "bold"),
                "  ",
                f"{count:<{_COUNT_WIDTH}}",
                "  ",
                (f"{rationale:<{_RATIONALE_WIDTH}}", "dim"),
                "  ",
                *_location_spans(location),
            )
        )

    # --------------------------------------------------------------------------
    #  Factory methods
    # --------------------------------------------------------------------------
    @classmethod
    def shared(cls) -> VerbosityWriter:
        """Return the writer that all threads share, and create it at the first call.

        No lock protects the creation. Counting contexts call this method while they open and close, and an
        interrupt that arrives while a lock is acquired can leave that lock held forever.

        When 2 threads create a writer at the same time, `setdefault` keeps the first one, and both threads
        get it.
        """
        writer = cls._shared_writer_dict.get("writer")
        if writer is None:
            writer = cls._shared_writer_dict.setdefault("writer", cls())
        return writer


# ==================================================================================================
#  Helpers
# ==================================================================================================
def _location_spans(location: str) -> tuple[tuple[str, str], ...]:
    """Split a location such as `file.py:42` into styled parts for rich.

    The file name is dimmed and the line number is not, because readers look for the line number.

    Args:
        location: A location as `file.py:42`, or a text without a line number, which is dimmed as a whole.
    """
    file_name, separator, line_number = location.rpartition(":")
    if not separator:
        return ((location, "dim"),)
    else:
        return ((f"{file_name}:", "dim"), (line_number, "default"))
