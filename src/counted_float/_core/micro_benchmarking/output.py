"""This module holds the console on which all benchmarks print their progress.

They share 1 console, so `output_quiet` can silence all of them at once. The flop counts are separate per
thread, but the console is not, because benchmarks run on 1 thread.

Markup is off, because the texts contain square brackets, which rich would read as style tags.
"""

from collections.abc import Generator
from contextlib import contextmanager

from rich.console import Console

console = Console(markup=False, highlight=False)


@contextmanager
def output_quiet(quiet: bool) -> Generator[None]:
    """Silence the console during the with-block if `quiet` is True, and restore its earlier state afterward.

    If `quiet` is False, the console prints during the block, even if it was silent before.
    """
    previous = console.quiet
    console.quiet = quiet
    try:
        yield
    finally:
        console.quiet = previous
