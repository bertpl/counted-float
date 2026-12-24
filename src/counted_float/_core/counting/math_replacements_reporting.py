"""Each function in this module replaces a `math` function that can't be counted, such as `math.frexp`.

A replacement counts nothing. When an argument is a `CountedFloat`, and the calling thread reports uncounted
operations, the replacement reports the call: as a printed line, or as an exception at `Verbosity.ERROR`.

`REPORTING_REPLACEMENTS` lists the replacements. `math_patching` puts them into `math` only while a context
with another verbosity than `Verbosity.OFF` is open.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .counted_float import CountedFloat
from .thread_counter import thread_reporting_level
from .verbosity import Verbosity, report_uncounted_operation

if TYPE_CHECKING:
    from collections.abc import Callable

# The math functions that meet CountedFloat values without counting them, mapped to what each such
# call costs the count. Kept in step with the coverage table in the math-patching docs: the
# not-instrumented functions hand back plain floats, which stops counting downstream. Their
# replacements only report — the results are the originals', untouched.
_BREAKS_CONTAGION = "uncounted; result is a plain float"
_UNCOUNTED_MATH: dict[str, str] = {
    "frexp": _BREAKS_CONTAGION,
    "ldexp": _BREAKS_CONTAGION,
    "modf": _BREAKS_CONTAGION,
    "nextafter": _BREAKS_CONTAGION,
    "ulp": _BREAKS_CONTAGION,
}
# The functions that the replacements below call. `math_patching` fills this dict when it installs the
# replacements, and never clears it: when the last reporting thread stops, a replacement can still be
# running on another thread.
_uncounted_originals: dict[str, Callable[..., object]] = {}


def _make_uncounted_wrapper(name: str, consequence: str) -> Callable[..., object]:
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
        # Keyword values are scanned too: math.isclose takes its tolerances by keyword, and a
        # CountedFloat there is as unseen by the count as one in a positional slot.
        level = thread_reporting_level()
        if level is not Verbosity.OFF and any(isinstance(arg, CountedFloat) for arg in (*args, *kwargs.values())):
            report_uncounted_operation(level, name, consequence)
        return _uncounted_originals[name](*args, **kwargs)

    return replacement


REPORTING_REPLACEMENTS: dict[str, Callable[..., object]] = {
    name: _make_uncounted_wrapper(name, consequence) for name, consequence in _UNCOUNTED_MATH.items()
}
