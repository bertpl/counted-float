"""This module lists the modules of the `counting` package that create a thread's counter on first use.

A new thread has no counter, so its first read of `_TLS.flop_counts` raises `AttributeError`. The code that
counts a flop catches that error and calls `_create_thread_state`, which creates the counter.

`THREAD_STATE_CREATING_MODULES` holds each module that imports `_create_thread_state` by name; a module that
calls it as `thread_counter._create_thread_state()` is not found.

The list is built from the package, not written by hand, because no test would fail if a new module were
missing from a handwritten list.
"""

import pkgutil
from importlib import import_module
from types import ModuleType

from counted_float._core import counting
from counted_float._core.counting import thread_counter


def _modules_that_import_create_thread_state() -> list[ModuleType]:
    """Return each module below `counting` that has the name `_create_thread_state`, except `thread_counter`."""
    module_infos = pkgutil.walk_packages(counting.__path__, prefix=f"{counting.__name__}.")
    modules = [import_module(module_info.name) for module_info in module_infos]
    return [module for module in modules if module is not thread_counter and hasattr(module, "_create_thread_state")]


THREAD_STATE_CREATING_MODULES = _modules_that_import_create_thread_state()

# an empty list would only skip the tests that are parametrized with it, not fail them
assert THREAD_STATE_CREATING_MODULES, "no module of the counting package imports _create_thread_state"
