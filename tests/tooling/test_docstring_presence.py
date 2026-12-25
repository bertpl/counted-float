"""These tests check that every function and class of the package has a docstring.

ruff doesn't report a missing docstring in a module below `_core`, because its rules skip private modules.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parents[2] / "src" / "counted_float"

# The shipped flop weights were measured with exactly the code of these modules, so the files must not
# change, not even to add docstrings. The comments in `flops_probes` describe the probes.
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
def _names_without_docstring(source: str) -> Iterator[str]:
    """Yield the qualified name of each function and class without a docstring.

    The search leaves out 2 kinds of definitions:

    - Special methods, such as `__enter__`: Python defines when they are called.
    - Functions and classes inside a function: only that function uses them.
    """

    def names_without_docstring_in(node: ast.Module | ast.ClassDef, prefix: str) -> Iterator[str]:
        # Definitions inside an `if` or `try` statement are searched too. Those inside a function are not, so this
        # doesn't enter functions.
        pending_nodes = list(node.body)
        while pending_nodes:
            child = pending_nodes.pop(0)
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                is_special_method = child.name.startswith("__") and child.name.endswith("__")
                if not is_special_method and not ast.get_docstring(child):
                    yield prefix + child.name
                if isinstance(child, ast.ClassDef):
                    yield from names_without_docstring_in(child, prefix=f"{prefix}{child.name}.")
            else:
                pending_nodes.extend(ast.iter_child_nodes(child))

    yield from names_without_docstring_in(ast.parse(source), prefix="")


# ==================================================================================================
#  Tests
# ==================================================================================================
def test_every_function_and_class_has_a_docstring():
    """Only the exempt modules, and the simple replacements of `math` functions, lack docstrings."""
    # --- arrange ----------------------
    exempt_definitions = {(MODULE_OF_SIMPLE_MATH_REPLACEMENTS, name) for name in SIMPLE_MATH_REPLACEMENTS}

    # --- act --------------------------
    undocumented_definitions = {
        (path.relative_to(PACKAGE_DIR).as_posix(), name)
        for path in PACKAGE_DIR.rglob("*.py")
        if path.relative_to(PACKAGE_DIR).as_posix() not in EXEMPT_MODULES
        for name in _names_without_docstring(path.read_text(encoding="utf-8"))
    }

    # --- assert -----------------------
    assert not undocumented_definitions - exempt_definitions, "these functions or classes need a docstring"
    assert not exempt_definitions - undocumented_definitions, (
        "these names are exempt without need: they have a docstring, or don't exist"
    )


@pytest.mark.parametrize("module", sorted(EXEMPT_MODULES))
def test_an_exempt_module_needs_its_exemption(module):
    """An exempt module has a function without a docstring."""
    # --- arrange ----------------------
    source = (PACKAGE_DIR / module).read_text(encoding="utf-8")

    # --- act / assert -----------------
    assert list(_names_without_docstring(source))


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
        ('def f():\n    """ """', ["f"]),
    ],
)
def test_names_without_docstring_are_found(source, expected):
    """A missing docstring is found at every place, except in a special method or a nested function."""
    # --- act / assert -----------------
    assert list(_names_without_docstring(source)) == expected
