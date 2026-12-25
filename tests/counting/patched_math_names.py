"""This module lists the `math` functions that a counting context replaces, read from `math` itself.

- `PATCHED_FUNCTION_NAMES` holds the functions that every counting context replaces with a version that
  counts flops.
- `UNCOUNTED_FUNCTION_NAMES` holds the functions that a context replaces only when its verbosity reports
  uncounted operations; their replacements count nothing.

Import this module only while no counting context is open. Each list comes from comparing `math` outside
a context with `math` inside one. An open context would already have replaced the functions, so the
comparison would find no difference and the lists would miss them.
"""

import math

from counted_float import FlopCountingContext, Verbosity


def _replaced_math_names(verbosity: Verbosity) -> set[str]:
    """Return the names whose function in `math` differs inside a context at this verbosity.

    Call this function only while no counting context is open.
    """
    original_math = {name: getattr(math, name) for name in dir(math)}
    with FlopCountingContext(verbosity=verbosity):
        return {name for name, function in original_math.items() if getattr(math, name) is not function}


PATCHED_FUNCTION_NAMES = sorted(_replaced_math_names(Verbosity.OFF))
UNCOUNTED_FUNCTION_NAMES = sorted(_replaced_math_names(Verbosity.WARNING) - set(PATCHED_FUNCTION_NAMES))

# an empty list would only skip the tests that are parametrized with it, not fail them
assert PATCHED_FUNCTION_NAMES, "no math function is replaced inside a counting context"
assert UNCOUNTED_FUNCTION_NAMES, "no math function is replaced only at Verbosity.WARNING"
