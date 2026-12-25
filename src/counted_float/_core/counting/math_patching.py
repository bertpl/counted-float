"""This module puts our replacements of `math` functions into `math` while they are needed, and then restores it.

It handles 2 sets of replacements:

- The **counting** replacements are installed while at least 1 `FlopCountingContext` is open. They come from
  `math_replacements_fixed_count` and `math_replacements_argument_dependent`.
- The **reporting** replacements report the calls of functions that can't be counted. They are installed while
  at least 1 open context has another verbosity than `Verbosity.OFF`, and come from
  `math_replacements_reporting`. Otherwise the functions that they replace stay untouched, because the
  replacements would have nothing to report.

Importing `counted_float` changes nothing in `math`.

Other packages may patch `math` too. The contract with them follows the conventions of unittest.mock.patch and
pytest's monkeypatch:

- Before a set is installed, we save the current functions of `math`, including the patches of other packages.
  Our replacements call these saved functions.
- When a set is no longer needed, we restore exactly the saved functions.
- A patch by another package works when it is nested with ours: applied before our replacements and removed
  after they are gone, or applied and removed while they are installed.
- A patch that is applied inside a context, and not removed before the last context closes, is not supported.
  It is lost when it patches a function that we replaced, because we restore the saved functions.
"""

from __future__ import annotations

import math
import threading
from typing import TYPE_CHECKING

from . import math_originals
from .math_replacements_argument_dependent import ARGUMENT_DEPENDENT_REPLACEMENTS
from .math_replacements_fixed_count import FIXED_COUNT_REPLACEMENTS
from .math_replacements_reporting import REPORTING_REPLACEMENTS, _uncounted_originals

if TYPE_CHECKING:
    from collections.abc import Callable

# The reporting replacements are not in this table, because they are installed and removed separately.
_PATCHES: dict[str, Callable[..., object]] = {**FIXED_COUNT_REPLACEMENTS, **ARGUMENT_DEPENDENT_REPLACEMENTS}

# the math functions saved at patch time, to be restored at unpatch time
_saved_originals: dict[str, object] = {}

# number of currently active FlopCountingContext instances; patches are applied on the 0->1
# transition and removed on the 1->0 transition, so nested contexts behave correctly
# (guarded by _patch_lock: concurrent first-entries must not double-capture or interleave
#  capture with patch application)
_active_context_count = 0

# number of threads currently reporting; the reporting replacements are installed on the 0->1
# transition and removed on the 1->0 one, so they exist only while someone is listening
_reporting_thread_count = 0

_patch_lock = threading.Lock()


def _capture_originals() -> None:
    """Save the current `math` functions, for the replacements to call and for restoring `math` later.

    `_saved_originals` holds the functions to restore, and is cleared once they are restored. `math_originals` holds the
    functions that the replacements call, and is never cleared: when `math` is restored, a replacement can
    still be running on another thread.

    Call this function only while the counting replacements are not installed. Otherwise it would save the
    replacements as the originals.
    """
    _saved_originals.clear()
    for name in _PATCHES:
        current = getattr(math, name)
        _saved_originals[name] = current
        setattr(math_originals, name, current)


def apply_math_patches() -> None:
    """Apply the counting replacements to the math module (refcounted; see module docstring)."""
    global _active_context_count
    with _patch_lock:
        _active_context_count += 1
        if _active_context_count == 1:
            _capture_originals()
            for name, replacement in _PATCHES.items():
                setattr(math, name, replacement)


def remove_math_patches() -> None:
    """Undo apply_math_patches; the math module is restored once the last context exits."""
    global _active_context_count
    with _patch_lock:
        if _active_context_count == 0:
            # nothing is patched, so there is nothing to undo. Restoring here would re-apply a
            # snapshot taken before the last context exited, silently overwriting whatever has
            # patched math since.
            return
        _active_context_count -= 1
        if _active_context_count == 0:
            # restore the snapshot unconditionally, assuming LIFO patching discipline of any other
            # patching packages (see module docstring for the exact contract)
            for name, saved in _saved_originals.items():
                setattr(math, name, saved)
            _saved_originals.clear()


def apply_uncounted_math_patches() -> None:
    """Install the reporting replacements (refcounted; see module docstring).

    Called when a thread starts reporting. The replacements stay installed until the last such
    thread stops, which is always inside the with-block of the context that made it report — so
    this patch set's lifetime is strictly nested inside the counting replacements'.
    """
    global _reporting_thread_count
    with _patch_lock:
        _reporting_thread_count += 1
        if _reporting_thread_count == 1:
            for name, replacement in REPORTING_REPLACEMENTS.items():
                _uncounted_originals[name] = getattr(math, name)
                setattr(math, name, replacement)


def remove_uncounted_math_patches() -> None:
    """Undo apply_uncounted_math_patches; restored once the last reporting thread stops."""
    global _reporting_thread_count
    with _patch_lock:
        if _reporting_thread_count == 0:
            return  # nothing is installed, so there is nothing to undo
        _reporting_thread_count -= 1
        if _reporting_thread_count == 0:
            for name, original in _uncounted_originals.items():
                setattr(math, name, original)
