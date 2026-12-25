"""This module computes geometric means."""

import math


def geo_mean(values: list[float | int]) -> float:
    """Return the geometric mean of the values.

    - If a value is 0, the result is 0.0.
    - Otherwise, if a value is NaN, the result is NaN.

    The mean is computed from logarithms, because the product of many or large values can overflow.

    Raises:
        ValueError: If there are no values, or if a value is negative.
    """
    if len(values) == 0:
        raise ValueError("geo_mean of an empty list is undefined")
    if any(v < 0 for v in values):
        raise ValueError("geo_mean requires non-negative values")
    if any(v == 0 for v in values):
        return 0.0
    else:
        return math.exp(math.fsum(math.log(v) for v in values) / len(values))
