"""This module lists the modules of the `counting` package that contain the inlined lazy-init idiom.

In that idiom, a counting line has an `except AttributeError` handler that calls `_create_thread_state`,
for the first counted flop of a thread. So each module that imports `_create_thread_state` is in the
list. A new module gets there by itself, because nothing would fail if somebody forgot to add it.
"""

import pkgutil
from importlib import import_module
from types import ModuleType

from counted_float._core import counting
from counted_float._core.counting import thread_counter


def _modules_that_import_create_thread_state() -> list[ModuleType]:
    """Return each module below `counting` that has the name `_create_thread_state`, except its owner."""
    module_infos = pkgutil.walk_packages(counting.__path__, prefix=f"{counting.__name__}.")
    modules = [import_module(module_info.name) for module_info in module_infos]
    return [module for module in modules if module is not thread_counter and hasattr(module, "_create_thread_state")]


LAZY_INIT_MODULES = _modules_that_import_create_thread_state()

# an empty list would only skip the tests that are parametrized with it, not fail them
assert LAZY_INIT_MODULES, "no module of the counting package imports _create_thread_state"
