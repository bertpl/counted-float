"""This module builds a replacement for each `math` function that can't be counted, such as `math.frexp`.

A replacement counts nothing. When an argument is a `CountedFloat`, and the calling thread reports uncounted
operations, the replacement reports the call: as a printed line, or as an exception at `Verbosity.ERROR`.

`REPORTING_REPLACEMENTS` lists the replacements, and `math_patching` puts them into `math`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import math_originals
from .counted_float import CountedFloat
from .thread_counter import thread_reporting_level
from .verbosity import Verbosity, report_uncounted_operation

if TYPE_CHECKING:
    from collections.abc import Callable

# This dict maps each `math` function that is not counted to the consequence of calling it with a
# `CountedFloat`. The functions return plain floats, so later operations on their results are not counted
# either. The coverage table in the math-patching docs takes these functions from this dict.
_BREAKS_CONTAGION = "uncounted; result is a plain float"
_UNCOUNTED_MATH: dict[str, str] = {
    "frexp": _BREAKS_CONTAGION,
    "ldexp": _BREAKS_CONTAGION,
    "modf": _BREAKS_CONTAGION,
    "nextafter": _BREAKS_CONTAGION,
    "ulp": _BREAKS_CONTAGION,
}


def _make_reporting_replacement(name: str, consequence: str) -> Callable[..., object]:
    """Build the replacement of 1 `math` function that can't be counted.

    Args:
        name: Name of the `math` function.
        consequence: What it means for the count that a call is not counted; this text is part of the report.

    Returns:
        A function that reports the call if the calling thread reports uncounted operations, and then calls
        the original function. At `Verbosity.ERROR`, the report is an exception, so the original function is
        not called.
    """

    def replacement(*args: object, **kwargs: object) -> object:
        """Report the call if needed, and then call the original function."""
        # The level is tested first, so that a thread that doesn't report skips the loop over the arguments. A
        # paused thread doesn't report either.
        #
        # Keyword arguments are tested too, because a `CountedFloat` that is passed by keyword is not counted
        # either.
        level = thread_reporting_level()
        if level is not Verbosity.OFF and any(type(arg) is CountedFloat for arg in (*args, *kwargs.values())):
            report_uncounted_operation(level, name, consequence)
        return getattr(math_originals, name)(*args, **kwargs)

    return replacement


REPORTING_REPLACEMENTS: dict[str, Callable[..., object]] = {
    name: _make_reporting_replacement(name, consequence) for name, consequence in _UNCOUNTED_MATH.items()
}
