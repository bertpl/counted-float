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
from .math_replacements_reporting import REPORTING_REPLACEMENTS

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


# ==================================================================================================
#  MathPatchSet
# ==================================================================================================
class MathPatchSet:
    """A patch set keeps its replacements in `math` while at least 1 counting context needs them.

    An interrupt, such as Ctrl-C, can stop `add_context` or `remove_context` at any step. The caller must then
    call `remove_context`, which undoes an interrupted `add_context` and completes an interrupted
    `remove_context`. The call is safe while other contexts are open, because of 2 properties:

    - The contexts are remembered, not counted. Removing a context a second time, or one that was never
      added, changes nothing for the other contexts.
    - Installing also works when some of the replacements are in `math` already, so another thread can open a
      context between the interrupt and the call of `remove_context`.
    """

    # --------------------------------------------------------------------------
    #  Constructor
    # --------------------------------------------------------------------------
    def __init__(self, replacements: Mapping[str, Callable[..., object]]) -> None:
        """Define the set, without installing it.

        Args:
            replacements: Maps the name of each `math` function to its replacement. `math_originals` must
                have the same names, because the original functions are saved there.
        """
        self.replacements = dict(replacements)

        # The contexts that need the replacements now, by id. The dict holds the contexts themselves too, so
        # that Python can't give the id of one of them to a new object.
        self._contexts: dict[int, object] = {}

        # The flag is True from just before the first replacement is installed until all originals are restored
        self._needs_restore = False

        # Contexts of several threads share the set. The lock is an RLock, because only that type raises
        # an error when a thread releases it without holding it; `_acquire_lock_and_run` relies on that error.
        self._lock = threading.RLock()

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def add_context(self, context: object) -> None:
        """Remember that a context needs the replacements, and install them if it is the first one.

        If an interrupt stops this call, the caller must call `remove_context` for the same context.
        """
        self._acquire_lock_and_run(self._add_context_locked, context)

    def remove_context(self, context: object) -> None:
        """Forget a context, and restore the original functions if no other context needs the replacements.

        If an interrupt stops this call, the caller must call it again for the same context.
        """
        self._acquire_lock_and_run(self._remove_context_locked, context)

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    def _acquire_lock_and_run(self, action: Callable[[object], None], context: object) -> None:
        """Run `action(context)` while holding the lock, and release the lock even after an interrupt.

        `with self._lock` doesn't guarantee that: an interrupt can arrive when the lock is acquired and the
        `with` block has not started yet. Nothing would release the lock then, and the next context on
        another thread would wait forever.
        """
        try:
            self._lock.acquire()
            action(context)
        finally:
            try:
                self._lock.release()
            except RuntimeError as error:
                # "cannot release un-acquired lock" means that the interrupt arrived before this thread had the
                # lock. Any other RuntimeError comes from a signal handler, and the caller must get it.
                if "un-acquired" not in str(error):
                    raise

    def _add_context_locked(self, context: object) -> None:
        """Install the replacements if no context needs them yet, and then remember the context.

        The context is remembered only after the installation, because nothing is installed while another context
        is remembered. If the installation is interrupted, the next context then still installs all replacements.
        """
        if not self._contexts:
            self._install_replacements()
        self._contexts[id(context)] = context
        # A signal handler can open and close a context of its own during the installation. Closing that context
        # restores `math`, so the replacements must be installed again. This check comes after the context is
        # remembered, because no handler can restore `math` from then on.
        if not self._needs_restore:
            self._install_replacements()

    def _remove_context_locked(self, context: object) -> None:
        """Forget the context, and then restore the original functions if no context is left.

        The context is forgotten first: if restoring `math` is interrupted, no context counts as open, and the
        next one installs all replacements again.
        """
        self._contexts.pop(id(context), None)
        if self._needs_restore and not self._contexts:
            self._restore_originals()

    def _install_replacements(self) -> None:
        """Save the current functions of `math` in `math_originals`, and then replace them.

        All functions are saved before the first one is replaced. Otherwise, an interrupt could leave some
        functions unsaved, and restoring `math` would then put outdated functions, saved for an earlier
        context, into it.
        """
        for name, replacement in self.replacements.items():
            current = getattr(math, name)
            # `math` can hold our replacement already, in 2 cases:
            #   - installing or restoring was interrupted;
            #   - another package applied a patch inside a context and removes it after that context has closed,
            #     which puts our replacement back.
            # If we saved the replacement as its own original, it would call itself without end. The function
            # that was saved before is still the right one.
            if current is not replacement:
                setattr(math_originals, name, current)
        self._needs_restore = True
        for name, replacement in self.replacements.items():
            setattr(math, name, replacement)

    def _restore_originals(self) -> None:
        """Put the saved functions back into `math`.

        `math_originals` keeps them, because a replacement can still be running on another thread.
        """
        for name in self.replacements:
            setattr(math, name, getattr(math_originals, name))
        self._needs_restore = False


# ==================================================================================================
#  The 2 sets of replacements
# ==================================================================================================
COUNTING_PATCHES = MathPatchSet({**FIXED_COUNT_REPLACEMENTS, **ARGUMENT_DEPENDENT_REPLACEMENTS})
REPORTING_PATCHES = MathPatchSet(REPORTING_REPLACEMENTS)
