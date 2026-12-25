"""This module finds the line of user code that a report is about, and formats it for printing.

Finding and formatting are 2 functions, because an uncounted operation is reported only once per line of code.
Every such operation needs its location, to look up whether it was reported before, but only the first one is
formatted, which is the slower step.
"""

from __future__ import annotations

import sys
from pathlib import Path

_PACKAGE = "counted_float"
_PACKAGE_PREFIX = "counted_float."
_UNKNOWN = "<unknown>"

# `locate_call` returns this location when all frames on the stack belong to this package. That doesn't happen
# in user code, because the module that Python started with is always on the stack. It can happen when the
# package runs counted code itself.
UNKNOWN_LOCATION = (_UNKNOWN, 0)


def locate_call() -> tuple[str, int]:
    """Return the file path and the line number of the user code that is running now.

    This is the innermost stack frame outside this package, so the location is the expression that the user
    wrote, and not the operator or replacement that counted it.

    Returns:
        The file path and the line number, or `UNKNOWN_LOCATION` if every frame belongs to this package.
    """
    frame = sys._getframe(1)  # noqa: SLF001 -- the documented way to walk the Python stack
    while frame is not None:
        module_name = frame.f_globals.get("__name__", "")
        if module_name != _PACKAGE and not module_name.startswith(_PACKAGE_PREFIX):
            return frame.f_code.co_filename, frame.f_lineno
        frame = frame.f_back
    return UNKNOWN_LOCATION


def format_location(location: tuple[str, int]) -> str:
    """Format a location of `locate_call` as `file.py:42`, or as `<unknown>` for `UNKNOWN_LOCATION`.

    Only the name of the file is kept, without its folder, so that the printed lines stay short.
    """
    file_path, line_number = location
    if file_path == _UNKNOWN:
        return _UNKNOWN
    else:
        return f"{Path(file_path).name}:{line_number}"
