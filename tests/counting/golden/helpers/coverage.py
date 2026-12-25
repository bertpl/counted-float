"""Coverage is measured by execution: an instrumented corpus run reports the operations it reached."""

import math
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field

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
    #  Helpers
    # --------------------------------------------------------------------------
    @contextmanager
    def _recording(self) -> Iterator[None]:
        """Count flops, and record each operation that the block reaches.

        The recorders wrap the counting replacements that the context installs in `math`, so the operations
        still count. They are removed before the context closes: removing them later would put the counting
        replacements back into `math`.
        """
        with FlopCountingContext():
            original_math = {name: getattr(math, name) for name in PATCHED_FUNCTION_NAMES}
            original_dunders = {name: getattr(CountedFloat, name) for name in reachable_dunders()}
            try:
                for name, original in original_math.items():
                    setattr(math, name, self._recorder(self.math_names, name, original))
                for name, original in original_dunders.items():
                    setattr(CountedFloat, name, self._recorder(self.dunders, name, original))
                yield
            finally:
                for name, original in original_math.items():
                    setattr(math, name, original)
                for name, original in original_dunders.items():
                    setattr(CountedFloat, name, original)

    @staticmethod
    def _recorder(reached_names: set[str], name: str, original: Callable[..., object]) -> Callable[..., object]:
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

        Rows whose availability gate is unmet are skipped, so on an interpreter lacking an
        operation the corresponding names are absent from both the covered set and the expected set.
        """
        coverage = cls()
        with coverage._recording():
            for row in ROWS:
                if gate_reason(row.requires):
                    continue
                # A raising row still reached the operation it pins; the exception itself is the
                # golden test's business, not this run's.
                with suppress(Exception):
                    row.probe(CountedFloat)
        return coverage


def reachable_dunders() -> set[str]:
    """Return the `CountedFloat` dunders a corpus probe can reach."""
    own = {name for name, value in vars(CountedFloat).items() if name.startswith("__") and callable(value)}
    return own - _UNREACHABLE_DUNDERS
