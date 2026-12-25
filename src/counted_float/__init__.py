"""This package counts the floating-point operations (flops) of Python code.

Calculate with `CountedFloat` values inside a `FlopCountingContext` to count them.
"""

from importlib.metadata import PackageNotFoundError, version

import counted_float.config as config

try:
    __version__ = version("counted-float")
except PackageNotFoundError:  # the code runs from a source tree that is not installed
    __version__ = "0.0.0"

from ._core.counting import (
    CountedFloat,
    FlopCountingContext,
    PauseFlopCounting,
    UncountedOperationError,
    Verbosity,
)
from ._core.models import FlopCounts, FlopType, FlopWeights, Quantiles, SystemInfo
from ._core.weights import BuiltInData

__all__ = [
    "BuiltInData",
    "CountedFloat",
    "FlopCountingContext",
    "FlopCounts",
    "FlopType",
    "FlopWeights",
    "PauseFlopCounting",
    "Quantiles",
    "SystemInfo",
    "UncountedOperationError",
    "Verbosity",
    "__version__",
    "config",
]
