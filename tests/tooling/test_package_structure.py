"""These tests check that packages below `_core` import only downward, and that `pyproject.toml` names real paths."""

import ast
import re
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE = REPO_ROOT / "src" / "counted_float" / "_core"

# Each package may import only the packages before it in this list; an import of a later package points
# upward.
PACKAGES_FROM_LOW_TO_HIGH = [
    "utils",
    "compatibility",
    "models",
    "counting",
    "micro_benchmarking",
    "benchmarking",
    "evaluation",
]

# These imports point upward. Each sits inside a function, so that loading the models doesn't load
# `counting` or `benchmarking`.
ACCEPTED_UPWARD_IMPORTS = {
    ("models/flop_counts.py", "counting"),
    ("models/flops_benchmark_meta_data.py", "benchmarking"),
}


# ==================================================================================================
#  Import direction
# ==================================================================================================
def _imported_core_packages(module: Path) -> Iterator[tuple[str, bool]]:
    """Yield each package below `_core` that a module imports by its absolute path, and whether at module level."""
    tree = ast.parse(module.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            # in `from counted_float._core import x`, x is the package, so each path includes the imported name
            paths = [f"{node.module}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.Import):
            paths = [alias.name for alias in node.names]
        else:
            continue
        for package in {match[1] for path in paths if (match := re.match(r"counted_float\._core\.(\w+)", path))}:
            yield package, node in tree.body


def _upward_imports() -> Iterator[tuple[str, str, bool]]:
    """Yield for each upward import its module, the imported package, and whether it is at module level."""
    for package in PACKAGES_FROM_LOW_TO_HIGH:
        for module in (CORE / package).rglob("*.py"):
            for imported_package, is_at_module_level in _imported_core_packages(module):
                if PACKAGES_FROM_LOW_TO_HIGH.index(imported_package) > PACKAGES_FROM_LOW_TO_HIGH.index(package):
                    yield module.relative_to(CORE).as_posix(), imported_package, is_at_module_level


def test_the_order_names_every_package() -> None:
    # --- act --------------------------
    packages = {path.parent.name for path in CORE.glob("*/__init__.py")}

    # --- assert -----------------------
    assert packages == set(PACKAGES_FROM_LOW_TO_HIGH)


def test_packages_import_only_downward() -> None:
    # --- act --------------------------
    upward_imports = list(_upward_imports())

    # --- assert -----------------------
    assert {(module, imported_package) for module, imported_package, _ in upward_imports} == ACCEPTED_UPWARD_IMPORTS
    assert not any(is_at_module_level for _, _, is_at_module_level in upward_imports)


# ==================================================================================================
#  Paths in pyproject.toml
# ==================================================================================================
def _strings(value: object) -> Iterator[str]:
    """Yield every string in a parsed TOML value, table keys included."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def _named_paths() -> list[str]:
    """Return the src, tests and scripts paths in `pyproject.toml`, including the `::test_name` that some end with."""
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pattern = re.compile(r"(?:^|=)((?:src|tests|scripts)(?:/[^:]*)?(?:::\w+)?)$")
    return sorted({match[1] for text in _strings(pyproject) if (match := pattern.search(text))})


@pytest.mark.parametrize("named_path", _named_paths())
def test_pyproject_names_only_paths_and_tests_that_exist(named_path: str) -> None:
    """Each named path or test exists, because a setting for a missing one silently does nothing."""
    # --- act --------------------------
    path, _, test_name = named_path.partition("::")
    matches = list(REPO_ROOT.glob(path))

    # --- assert -----------------------
    assert matches
    if test_name:
        assert f"def {test_name}(" in matches[0].read_text(encoding="utf-8")
