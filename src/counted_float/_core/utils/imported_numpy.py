"""This module gives access to numpy without importing it, because numpy is an optional dependency."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType


def get_imported_numpy() -> ModuleType | None:
    """Return the numpy module if other code has imported it, and None otherwise.

    No object can be a numpy object when this function returns None.
    """
    numpy = sys.modules.get("numpy")
    # While another thread is still importing numpy, the module exists without some of its attributes.
    if all(hasattr(numpy, name) for name in ("ndarray", "generic", "timedelta64")):
        return numpy
    else:
        return None
