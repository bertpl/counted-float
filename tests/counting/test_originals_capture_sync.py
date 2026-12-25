"""Every patched `math` function must have a name in `math_originals`, and re-capture must set it again.

`math_originals` writes out a module-level name per patched function. That leaves the list of names written
in 2 places: these declarations and the tables of replacements.

When a context opens and no other is open, `_capture_originals` sets the names to the current functions of
`math`. In this module, that is called the re-capture. It loops over the table of counting replacements, so it
needs no list of names of its own.

The tests here check that the 2 lists agree, and that the re-capture sets every name that the replacements
read. Static analysis can't check the re-capture, because it sets module attributes by a computed name.
"""

import ast
import math
from pathlib import Path

from counted_float._core.counting import math_originals, math_patching
from counted_float._core.counting.math_patching import _PATCHES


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
    assert available == set(_PATCHES), (
        f"declared but not patched: {sorted(available - set(_PATCHES))}; "
        f"patched with no original to call: {sorted(set(_PATCHES) - available)}"
    )


def test_recapture_rebinds_every_original():
    """Re-capture must rebind every name in `math_originals` that a counting replacement calls."""
    # --- arrange ----------------------
    originals = {name: getattr(math_originals, name) for name in _PATCHES}
    sentinel = object()
    for name in originals:
        setattr(math_originals, name, sentinel)

    # --- act --------------------------
    try:
        math_patching._capture_originals()
        still_sentinel = [name for name in originals if getattr(math_originals, name) is sentinel]
    finally:
        for name, original in originals.items():
            setattr(math_originals, name, original)

    # --- assert -----------------------
    assert not still_sentinel, f"never rebound by the re-capture: {sorted(still_sentinel)}"
