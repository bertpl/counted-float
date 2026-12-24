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
    """A set of replacements that is in `math` while at least 1 counting context needs it.

    An interrupt, such as Ctrl-C, can stop `add_context` or `remove_context` at any step. The caller must then
    call `remove_context`, which undoes an interrupted `add_context` and completes an interrupted
    `remove_context`. 2 properties make this safe while other contexts are open:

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

        # True from just before the first replacement is installed until all originals are restored
        self._is_installed = False

        # Contexts of several threads share the set. The lock is an RLock, because only that type raises
        # an error when a thread releases it without holding it; `_run_locked` relies on that error.
        self._lock = threading.RLock()

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def add_context(self, context: object) -> None:
        """Remember that a context needs the replacements, and install them if it is the first one."""
        self._run_locked(self._add, context)

    def remove_context(self, context: object) -> None:
        """Forget a context, and restore the original functions if no other context needs the replacements."""
        self._run_locked(self._remove, context)

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    def _run_locked(self, action: Callable[[object], None], context: object) -> None:
        """Run `action(context)` while holding the lock, and release the lock even after an interrupt.

        `with self._lock` doesn't guarantee that: an interrupt can arrive when the lock is acquired and the
        `with` block has not started yet. Nothing would release the lock then, and the next context on
        another thread would wait forever.
        """
        try:
            self._lock.acquire()
            action(context)
        finally:
            try:  # noqa: SIM105 -- contextlib.suppress() adds steps at which an interrupt leaves the lock held
                self._lock.release()
            except RuntimeError:
                pass  # the interrupt arrived before this thread had the lock

    def _add(self, context: object) -> None:
        """Install the replacements if no context needs them yet, and then remember the context."""
        if not self._contexts:
            self._install()
        self._contexts[id(context)] = context

    def _remove(self, context: object) -> None:
        """Forget the context, and then restore the original functions if no context is left.

        The context is forgotten first: if the restore is interrupted, no context counts as open, and the next
        one installs all replacements again.
        """
        self._contexts.pop(id(context), None)
        if self._is_installed and not self._contexts:
            self._restore()

    def _install(self) -> None:
        """Save the current functions of `math` in `math_originals`, and then replace them.

        All functions are saved before the first one is replaced. If only some of them were, a restore after an
        interrupt would put functions from an earlier context back for the others.
        """
        for name, replacement in self.replacements.items():
            current = getattr(math, name)
            # `math` can hold our replacement already: after an interrupted restore, or when a patch that was
            # applied inside a context is removed after it. Saved as its own original, the replacement would
            # call itself without end. The function that was saved before is still the right one.
            if current is not replacement:
                setattr(math_originals, name, current)
        self._is_installed = True
        for name, replacement in self.replacements.items():
            setattr(math, name, replacement)

    def _restore(self) -> None:
        """Put the saved functions back into `math`.

        `math_originals` keeps them, because a replacement can still be running on another thread.
        """
        for name in self.replacements:
            setattr(math, name, getattr(math_originals, name))
        self._is_installed = False


# ==================================================================================================
#  The 2 sets of replacements
# ==================================================================================================
COUNTING_PATCHES = MathPatchSet({**FIXED_COUNT_REPLACEMENTS, **ARGUMENT_DEPENDENT_REPLACEMENTS})
REPORTING_PATCHES = MathPatchSet(REPORTING_REPLACEMENTS)
