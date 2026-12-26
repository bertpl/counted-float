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
    """
    numpy = sys.modules.get("numpy")
    # While another thread is still importing numpy, the module exists without some of its attributes. These names
    # are the attributes that the callers use, so a caller that uses another attribute has to add it here.
    if hasattr(numpy, "ndarray") and hasattr(numpy, "generic") and hasattr(numpy, "timedelta64"):
        return numpy
    else:
        return None
