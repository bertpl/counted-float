"""The names of the `math` functions that a counting context replaces, read from `math` itself.

Both lists are computed once, at import, because no context may be open while they are: inside a
context, `math` already holds the replacements, so a comparison would find no difference.
"""

import math

from counted_float import FlopCountingContext, Verbosity


def _replaced_math_names(verbosity: Verbosity) -> set[str]:
    """Return the names whose function in `math` differs inside a context at this verbosity."""
    outside = {name: getattr(math, name) for name in dir(math)}
    with FlopCountingContext(verbosity=verbosity):
        return {name for name, function in outside.items() if getattr(math, name) is not function}


PATCHED_FUNCTION_NAMES = sorted(_replaced_math_names(Verbosity.OFF))
UNCOUNTED_FUNCTION_NAMES = sorted(_replaced_math_names(Verbosity.WARNING) - set(PATCHED_FUNCTION_NAMES))

# an empty list would only skip the tests that are parametrized with it, not fail them
assert PATCHED_FUNCTION_NAMES, "no math function is replaced inside a counting context"
assert UNCOUNTED_FUNCTION_NAMES, "no math function is reported at Verbosity.WARNING"
