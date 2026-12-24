"""Every patched `math` function must have a name in `math_originals`, and re-capture must rebind it.

`math_originals` declares a module-level name per patched function, because the replacements call
`math_originals.<name>`, and a type checker can't resolve a name that is created at runtime. That
leaves the list of names written in 2 places: these declarations and the tables of replacements.

Everything downstream of the declarations is derived. Re-capture rebinds them in a loop over the
patch table rather than name by name, so there is no third or fourth copy to drift. The 2 tests
here cover exactly what remains: that the 2 lists agree, and that the loop really does move the
names that the replacements read — the one thing no amount of reading the source can confirm,
since setting a module attribute by a computed name is invisible to static analysis.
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

    Compared over the functions this interpreter actually has: the names are declared
    unconditionally (with a stand-in where the function is absent), while the patch table registers
    the version-gated ones only when they exist.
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
