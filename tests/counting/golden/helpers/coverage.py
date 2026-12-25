"""Coverage is measured by execution: an instrumented corpus run reports the operations it reached."""

import math
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field

import pytest

from counted_float import CountedFloat, FlopCountingContext
from tests.counting.golden.corpus import ROWS
from tests.counting.patched_math_names import PATCHED_FUNCTION_NAMES

from .runner import gate_reason

# Each entry names a dunder no corpus probe can reach, with the reason it cannot. The check
# excludes by name rather than working from an inclusion list: an operation added to
# `CountedFloat` is in scope by default, and staying out costs an entry here.
_UNREACHABLE_DUNDERS = {
    # `__init_subclass__` raises at class-definition time, so no probe can call it from inside
    # a running test.
    "__init_subclass__",
}


@dataclass
class CorpusCoverage:
    """A CorpusCoverage records the operations one full corpus run reached."""

    math_names: set[str] = field(default_factory=set)
    dunders: set[str] = field(default_factory=set)

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    @staticmethod
    def reachable_dunders() -> set[str]:
        """Return the `CountedFloat` dunders that a corpus probe can reach."""
        own = {name for name, value in vars(CountedFloat).items() if name.startswith("__") and callable(value)}
        return own - _UNREACHABLE_DUNDERS

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    @contextmanager
    def _recording(self) -> Iterator[None]:
        """Count flops, and record each operation that the block reaches."""
        # `patcher` restores the operations before the context closes, because the recorders replace the
        # counting replacements that the open context has installed in `math`
        with FlopCountingContext(), pytest.MonkeyPatch.context() as patcher:
            for name in PATCHED_FUNCTION_NAMES:
                patcher.setattr(math, name, self._build_recorder(self.math_names, name, getattr(math, name)))
            for name in self.reachable_dunders():
                original = getattr(CountedFloat, name)
                patcher.setattr(CountedFloat, name, self._build_recorder(self.dunders, name, original))
            yield

    @staticmethod
    def _build_recorder(reached_names: set[str], name: str, original: Callable[..., object]) -> Callable[..., object]:
        """Return a function that adds `name` to `reached_names` and then calls `original`."""

        def recorder(*args: object, **kwargs: object) -> object:
            reached_names.add(name)
            return original(*args, **kwargs)

        return recorder

    # --------------------------------------------------------------------------
    #  Factory methods
    # --------------------------------------------------------------------------
    @classmethod
    def from_corpus_run(cls) -> "CorpusCoverage":
        """Run every runnable corpus row once and return the operations that the run reached.

        A row is skipped when it needs something that is missing here, such as a `math` function of a later
        Python version, so the result doesn't hold such a function.
        """
        coverage = cls()
        with coverage._recording():
            for row in ROWS:
                if gate_reason(row.requires):
                    continue
                # a row that expects an error still reaches its operation; `test_golden_counting` checks the
                # error itself
                with suppress(Exception):
                    row.probe(CountedFloat)
        return coverage
