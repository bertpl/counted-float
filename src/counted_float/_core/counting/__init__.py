"""This package counts the flops of Python code that calculates with `CountedFloat` values.

- `counted_float` holds the number type whose operators count, and `math_patching` makes the functions of
  `math` count too.
- `thread_counter` holds the counts of each thread, and `context_managers` measures or pauses the counting for
  a block of code.
- `verbosity` reports what is counted and what can't be counted.
"""

from .context_managers import FlopCountingContext, PauseFlopCounting
from .counted_float import CountedFloat
from .verbosity import UncountedOperationError, Verbosity
