"""These tests check that packages below `_core` import only downward, and that `pyproject.toml` names real paths."""

import ast
import re
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE = REPO_ROOT / "src" / "counted_float" / "_core"

# Each package may import only the packages before it.
PACKAGES_FROM_LOW_TO_HIGH = [
    "utils",
    "compatibility",
    "models",
    "counting",
    "micro_benchmarking",
    "benchmarking",
    "evaluation",
]

# These 2 imports point upward. Both sit inside a function, so that loading the models doesn't load the
# package above them.
ACCEPTED_UPWARD_IMPORTS = {
    ("models/flop_counts.py", "counting"),
    ("models/flops_benchmark_meta_data.py", "benchmarking"),
}


# ==================================================================================================
#  Import direction
# ==================================================================================================
def _imported_core_packages(module: Path) -> Iterator[tuple[str, ast.stmt]]:
    """Yield each package below `_core` that a module imports by its absolute path, with the statement."""
    for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            # `from counted_float._core import x` names the package as x, so the names belong to the path
            paths = [f"{node.module}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.Import):
            paths = [alias.name for alias in node.names]
        else:
            continue
        for package in {match[1] for path in paths if (match := re.match(r"counted_float\._core\.(\w+)", path))}:
            yield package, node


def _upward_imports() -> Iterator[tuple[str, str, bool]]:
    """Yield the module, the imported package and whether the import is at module level, per upward import."""
    for package in PACKAGES_FROM_LOW_TO_HIGH:
        for module in (CORE / package).rglob("*.py"):
            module_level = ast.parse(module.read_text(encoding="utf-8")).body
            module_level_lines = {statement.lineno for statement in module_level}
            for imported, statement in _imported_core_packages(module):
                if PACKAGES_FROM_LOW_TO_HIGH.index(imported) > PACKAGES_FROM_LOW_TO_HIGH.index(package):
                    yield module.relative_to(CORE).as_posix(), imported, statement.lineno in module_level_lines


def test_the_order_names_every_package() -> None:
    # --- act --------------------------
    packages = {path.parent.name for path in CORE.glob("*/__init__.py")}

    # --- assert -----------------------
    assert packages == set(PACKAGES_FROM_LOW_TO_HIGH)


def test_packages_import_only_downward() -> None:
    # --- act --------------------------
    upward_imports = list(_upward_imports())

    # --- assert -----------------------
    assert {(module, imported) for module, imported, _ in upward_imports} == ACCEPTED_UPWARD_IMPORTS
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
    """Return the paths below src, tests and scripts that `pyproject.toml` names, with a test name if it has one."""
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pattern = re.compile(r"(?:^|=)((?:src|tests|scripts)(?:/[^:]*)?(?:::\w+)?)$")
    return sorted({match[1] for text in _strings(pyproject) if (match := pattern.search(text))})


@pytest.mark.parametrize("named_path", _named_paths())
def test_pyproject_names_only_paths_and_tests_that_exist(named_path: str) -> None:
    """A lint exemption or mutation setting for a path that is gone would silently do nothing."""
    # --- act --------------------------
    path, _, test_name = named_path.partition("::")
    matches = list(REPO_ROOT.glob(path))

    # --- assert -----------------------
    assert matches
    if test_name:
        assert f"def {test_name}(" in matches[0].read_text(encoding="utf-8")
