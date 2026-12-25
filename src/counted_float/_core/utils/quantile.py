"""This module computes quantiles without numpy, which is only installed with the `benchmarking` extra."""

import math


def quantile(values: list[float], q: float) -> float:
    """Return a quantile of the values, interpolated linearly between the 2 nearest ones.

    The result is the same as that of `numpy.quantile` with its default settings.

    Args:
        values: The values, in any order.
        q: The quantile as a number from 0 to 1, such as 0.5 for the median.

    Raises:
        ValueError: If `values` is empty, or if `q` is not between 0 and 1.
    """
    if not values:
        raise ValueError("quantile of an empty sample is undefined")
    if not 0.0 <= q <= 1.0:
        raise ValueError(f"quantile q must lie in [0, 1], got {q}")

    ordered = sorted(values)
    virtual_index = (len(ordered) - 1) * q
    below, above = math.floor(virtual_index), math.ceil(virtual_index)
    if below == above:
        return ordered[below]

    # The interpolation starts from the nearer of the 2 values, as in numpy. Always starting from `low` would
    # give another rounding error near `high`.
    low, high = ordered[below], ordered[above]
    span = high - low
    fraction = virtual_index - below
    if fraction < 0.5:
        return low + span * fraction
    else:
        return high - span * (1.0 - fraction)
