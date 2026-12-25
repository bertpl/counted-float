"""This module builds a replacement for each `math` function that can't be counted, such as `math.frexp`.

A replacement counts nothing. When an argument is a `CountedFloat`, and the calling thread reports uncounted
operations, the replacement reports the call: as a printed line, or as an exception at `Verbosity.ERROR`.

`REPORTING_REPLACEMENTS` lists the replacements, and `math_patching` puts them into `math`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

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
# This dict maps each name to its original function, for the replacements below to call. `math_patching` fills
# the dict when it installs the replacements, and never clears it: when `math_patching` removes the
# replacements from `math`, one of them can still be running on another thread.
_uncounted_originals: dict[str, Callable[..., object]] = {}


def _make_reporting_replacement(name: str, consequence: str) -> Callable[..., object]:
    """Build the report-and-delegate replacement for one uninstrumented math function.

    Args:
        name: Name of the math function to replace.
        consequence: What the missing count costs, for the reported line.

    Returns:
        A replacement that reports the call while the calling thread is reporting, and otherwise
        behaves exactly like the replaced function. At ERROR the report is an exception,
        raised before the replaced function runs.
    """

    def replacement(*args: object, **kwargs: object) -> object:
        # the thread's reporting level is read first: it is OFF for every thread that is not
        # reporting — one that never counted, runs at level OFF, or is paused (paused operations are
        # deliberately uncounted, so they are not reported either) — so those threads skip the report
        # without walking the arguments.
        #
        # Keyword values are scanned too, because a CountedFloat passed by keyword is not counted either.
        level = thread_reporting_level()
        if level is not Verbosity.OFF and any(type(arg) is CountedFloat for arg in (*args, *kwargs.values())):
            report_uncounted_operation(level, name, consequence)
        return _uncounted_originals[name](*args, **kwargs)

    return replacement


REPORTING_REPLACEMENTS: dict[str, Callable[..., object]] = {
    name: _make_reporting_replacement(name, consequence) for name, consequence in _UNCOUNTED_MATH.items()
}
