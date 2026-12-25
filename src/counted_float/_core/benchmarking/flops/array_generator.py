"""This module generates the random input values of the benchmark probes."""

from __future__ import annotations

import random
from abc import ABC, abstractmethod

import numpy as np


# ==================================================================================================
#  ArrayGenerator
# ==================================================================================================
class ArrayGenerator(ABC):
    """An array generator creates arrays of random values between 2 limits.

    The values are balanced: high and low values compensate each other. Their mean is therefore the middle of
    the range. For a logarithmic range, their geometric mean is that of the 2 limits.

    Some probes, which are the timed loops of the benchmark, add or multiply all values, one after the other.
    With a suitable range, the sum or product of the values so far then stays bounded.
    """

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    @abstractmethod
    def new_array(self, size: int, rng: random.Random | None = None) -> np.ndarray:
        """Return a new array of `size` random values.

        Args:
            size: Number of values.
            rng: The random generator to use, which makes the values reproducible. Without it, Python's global
                one is used.
        """
        raise NotImplementedError

    # --------------------------------------------------------------------------
    #  Factory methods
    # --------------------------------------------------------------------------
    @classmethod
    def lin_range(cls, min_value: float, max_value: float) -> ArrayGenerator:
        """Create a generator of values whose mean is the middle of the range."""
        return ArrayGeneratorLinear(min_value, max_value)

    @classmethod
    def log_range(cls, min_value: float, max_value: float) -> ArrayGenerator:
        """Create a generator of values whose geometric mean is that of the 2 limits, which must be positive."""
        return ArrayGeneratorLog(min_value, max_value)


# ==================================================================================================
#  Linear and logarithmic range
# ==================================================================================================
class ArrayGeneratorLinear(ArrayGenerator):
    """This generator maps balanced values linearly to a range, so their mean is the middle of the range.

    For a range from -a to a, such as -1 to 1, the sum of any number of values from the start stays within the
    range.
    """

    def __init__(self, min_value: float, max_value: float) -> None:
        """Create a generator for the range from `min_value` to `max_value`."""
        self.min_value = min_value
        self.max_value = max_value

    def new_array(self, size: int, rng: random.Random | None = None) -> np.ndarray:
        """Return a new array; see `ArrayGenerator.new_array`."""
        uniform_values = 0.5 * (1.0 + _random_balanced_values(size, rng))  # these balanced values lie between 0 and 1
        return self.min_value + uniform_values * (self.max_value - self.min_value)


class ArrayGeneratorLog(ArrayGenerator):
    """This generator maps balanced values to a range on a logarithmic scale.

    The geometric mean of the values is that of the 2 limits. For a range from 1/a to a, such as 0.1 to 10,
    the product of any number of values from the start stays within the range.
    """

    def __init__(self, min_value: float, max_value: float) -> None:
        """Create a generator for the range from `min_value` to `max_value`, which must be positive."""
        self.min_value = min_value
        self.max_value = max_value

    def new_array(self, size: int, rng: random.Random | None = None) -> np.ndarray:
        """Return a new array; see `ArrayGenerator.new_array`."""
        uniform_values = 0.5 * (1.0 + _random_balanced_values(size, rng))  # these balanced values lie between 0 and 1
        return self.min_value * (self.max_value / self.min_value) ** uniform_values


# ==================================================================================================
#  Helpers
# ==================================================================================================
def _random_balanced_values(size: int, rng: random.Random | None = None) -> np.ndarray:
    """Return random values between -1 and 1 whose sum is 0, apart from rounding errors.

    The sum of any number of values from the start also stays between -1 and 1. Each value is drawn from the
    part of the range that keeps the sum within these limits, and the last value makes the sum 0.
    """
    uniform = rng.uniform if rng is not None else random.uniform
    cumsum = 0.0
    lst = []
    for _i in range(size - 1):
        next_min_value = max(-1.0, -1.0 - cumsum)
        next_max_value = min(1.0, 1.0 - cumsum)
        next_value = uniform(next_min_value, next_max_value)
        lst.append(next_value)
        cumsum += next_value
    lst.append(-cumsum)
    return np.array(lst)
