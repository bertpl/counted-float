"""These tests check that every function and class of the package has a docstring.

ruff doesn't report a missing docstring in a module below `_core`, because its rules skip private modules.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[2] / "src" / "counted_float"

# The shipped flop weights were measured with exactly the code of these modules, so the files don't change. The
# comments in `flops_probes` describe the probes.
EXEMPT_MODULES = {
    "_core/benchmarking/flops/flops_probes.py",
    "_core/benchmarking/flops/sumprod_port.py",
}

# Each of these replacements of a `math` function counts 1 flop, and the docstring of the module describes them
# together. The other replacements in the module need a docstring, because their counts are not obvious.
MODULE_OF_SIMPLE_MATH_REPLACEMENTS = "_core/counting/math_replacements_fixed_count.py"
SIMPLE_MATH_REPLACEMENTS = {
    f"math_{name}"
    for name in (
        *("sqrt", "cbrt", "log2", "log10", "log1p", "exp", "exp2", "expm1"),
        *("sin", "cos", "tan", "asin", "acos", "atan", "atan2"),
        *("sinh", "cosh", "tanh", "asinh", "acosh", "atanh"),
        *("fmod", "remainder", "gamma", "lgamma", "erf", "erfc"),
        *("fabs", "degrees", "radians", "copysign"),
    )
}


# ==================================================================================================
#  Helpers
# ==================================================================================================
def _missing_docstrings(source: str) -> Iterator[str]:
    """Yield the qualified name of each function and class without a docstring.

    2 kinds of functions are left out:

    - Special methods, such as `__enter__`: Python defines what they do.
    - Functions inside another function: only that function uses them.
    """

    def visit(node: ast.Module | ast.ClassDef, prefix: str) -> Iterator[str]:
        # The definitions can sit inside an `if` statement, but not inside a function, so functions are not searched.
        pending = list(node.body)
        while pending:
            child = pending.pop(0)
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                is_special_method = child.name.startswith("__") and child.name.endswith("__")
                if not is_special_method and ast.get_docstring(child) is None:
                    yield prefix + child.name
                if isinstance(child, ast.ClassDef):
                    yield from visit(child, prefix=f"{prefix}{child.name}.")
            else:
                pending.extend(grandchild for grandchild in ast.iter_child_nodes(child))

    yield from visit(ast.parse(source), prefix="")


# ==================================================================================================
#  Tests
# ==================================================================================================
def test_every_function_and_class_has_a_docstring():
    """Only the exempt modules, and the simple replacements of `math` functions, lack docstrings."""
    # --- arrange ----------------------
    exempt = {(MODULE_OF_SIMPLE_MATH_REPLACEMENTS, name) for name in SIMPLE_MATH_REPLACEMENTS}

    # --- act --------------------------
    missing = {
        (path.relative_to(SRC_DIR).as_posix(), name)
        for path in SRC_DIR.rglob("*.py")
        if path.relative_to(SRC_DIR).as_posix() not in EXEMPT_MODULES
        for name in _missing_docstrings(path.read_text(encoding="utf-8"))
    }

    # --- assert -----------------------
    assert not missing - exempt, "these functions or classes need a docstring"
    assert not exempt - missing, "these names are exempt without need: they have a docstring, or don't exist"


@pytest.mark.parametrize("module", sorted(EXEMPT_MODULES))
def test_an_exempt_module_needs_its_exemption(module):
    """An exempt module has a function without a docstring."""
    # --- arrange ----------------------
    source = (SRC_DIR / module).read_text(encoding="utf-8")

    # --- act / assert -----------------
    assert list(_missing_docstrings(source))


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("def f():\n    pass", ["f"]),
        ("async def f():\n    pass", ["f"]),
        ('def f():\n    """Do it."""', []),
        ("class A:\n    x = 1", ["A"]),
        ('class A:\n    """An A."""\n    def f(self):\n        pass', ["A.f"]),
        ("class A:\n    class B:\n        pass", ["A", "A.B"]),
        ("if True:\n    def f():\n        pass", ["f"]),
        ("try:\n    pass\nexcept ValueError:\n    def f():\n        pass", ["f"]),
        ('class A:\n    """An A."""\n    def __init__(self):\n        pass', []),
        ('def f():\n    """Do it."""\n    def g():\n        pass', []),
        ("def f():\n    # a comment is not a docstring\n    pass", ["f"]),
    ],
)
def test_missing_docstrings_are_found(source, expected):
    """A missing docstring is found at every place, except in a special method or a nested function."""
    # --- act / assert -----------------
    assert list(_missing_docstrings(source)) == expected
