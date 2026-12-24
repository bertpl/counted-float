"""Every patched `math` function must have a name in `math_originals`, and opening a context must set it again.

`math_originals` writes out a module-level name per patched function. That leaves the list of names written
in 2 places: these declarations and the tables of replacements.

When a context opens and no other is open, the names are set to the current functions of `math`. The code loops
over the replacements for that, so it needs no list of names of its own.

The tests here check that the 2 lists agree, and that every name that a replacement reads is set again. Static
analysis can't check that, because the names are set as module attributes by a computed name.
"""

import ast
import math
from pathlib import Path

import pytest

from counted_float import FlopCountingContext, Verbosity
from counted_float._core.counting import math_originals
from counted_float._core.counting.math_patching import COUNTING_PATCHES, REPORTING_PATCHES

REPLACED_NAMES = COUNTING_PATCHES.replacements.keys() | REPORTING_PATCHES.replacements.keys()


# ==================================================================================================
#  Helpers
# ==================================================================================================
def _declared_original_names() -> set[str]:
    """Return the public names that `math_originals` declares at module level."""
    tree = ast.parse(Path(math_originals.__file__ or "").read_text(encoding="utf-8"))
    return {
        target.id
        for node in tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name) and not target.id.startswith("_")
    }


# ==================================================================================================
#  Tests
# ==================================================================================================
def test_the_patch_table_matches_the_declared_originals():
    """Every patched function has a name in `math_originals`, and vice versa.

    The test compares only the functions that this interpreter has. `math_originals` declares every name (with
    a stand-in where the function is absent), while the table of counting replacements registers the
    version-gated functions only when they exist.
    """
    # --- arrange ----------------------
    declared = _declared_original_names()

    # --- act --------------------------
    available = {name for name in declared if hasattr(math, name)}

    # --- assert -----------------------
    assert declared, "no names found in math_originals -- were the declarations moved?"
    assert available == REPLACED_NAMES, (
        f"declared but not patched: {sorted(available - REPLACED_NAMES)}; "
        f"patched with no original to call: {sorted(REPLACED_NAMES - available)}"
    )


def test_opening_a_context_sets_every_original_again(monkeypatch: pytest.MonkeyPatch):
    """Opening a context must set every name in `math_originals` that a replacement calls."""
    # --- arrange ----------------------
    current_functions = {name: getattr(math, name) for name in REPLACED_NAMES}
    for name in REPLACED_NAMES:
        monkeypatch.setattr(math_originals, name, None)

    # --- act --------------------------
    # at this verbosity, a context installs both groups of replacements
    with FlopCountingContext(Verbosity.WARNING):
        originals = {name: getattr(math_originals, name) for name in REPLACED_NAMES}

    # --- assert -----------------------
    assert originals == current_functions
