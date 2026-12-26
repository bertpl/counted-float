import sys
from types import ModuleType, SimpleNamespace

import pytest

from counted_float._core.utils import get_imported_numpy


@pytest.mark.parametrize("attributes", [(), ("ndarray",), ("ndarray", "generic")])
def test_get_imported_numpy_ignores_a_partially_imported_numpy(
    monkeypatch: pytest.MonkeyPatch, attributes: tuple[str, ...]
) -> None:
    """The result is None as long as the numpy module lacks an attribute, as during its import in another thread."""
    # --- arrange ----------------------
    module = ModuleType("numpy")
    for name in attributes:
        setattr(module, name, object)
    monkeypatch.setitem(sys.modules, "numpy", module)

    # --- act / assert -----------------
    assert get_imported_numpy() is None


def test_get_imported_numpy_does_not_import_numpy(monkeypatch: pytest.MonkeyPatch) -> None:
    """The result is None when numpy is not imported, and numpy is still not imported afterwards."""
    # --- arrange ----------------------
    monkeypatch.delitem(sys.modules, "numpy", raising=False)

    # --- act / assert -----------------
    assert get_imported_numpy() is None
    assert "numpy" not in sys.modules


def test_get_imported_numpy_returns_a_completely_imported_numpy(monkeypatch: pytest.MonkeyPatch) -> None:
    """The result is the module in `sys.modules` once it has the attributes that the callers use."""
    # --- arrange ----------------------
    module = SimpleNamespace(ndarray=object, generic=object, timedelta64=object)
    monkeypatch.setitem(sys.modules, "numpy", module)

    # --- act / assert -----------------
    assert get_imported_numpy() is module
