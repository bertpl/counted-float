"""This module gives access to numpy without importing it, because numpy is an optional dependency."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType


def get_imported_numpy() -> ModuleType | None:
    """Return the numpy module if other code has imported it, and None otherwise.

    When this function returns None, a caller needs no check for numpy types, because no code can create a
    numpy object without importing numpy.

    A caller may use only the attributes that this function checks for, because the module lacks some attributes
    while another thread is still importing it. To use another attribute, add it to the check.
    """
    numpy = sys.modules.get("numpy")
    if hasattr(numpy, "ndarray") and hasattr(numpy, "generic") and hasattr(numpy, "timedelta64"):
        return numpy
    else:
        return None
