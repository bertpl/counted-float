"""This module rounds numbers to values that are easy to read."""

import math
from typing import Literal, get_args

RoundingMode = Literal["nearest_int", "10%"]

# The rounding mode "10%" uses these values between 1 and 10, and the same values times a power of 10 for
# other numbers. They are chosen as follows:
# - each value is about 10% larger than the one before it
# - the steps never get smaller, and are multiples of 0.1
# - all whole numbers from 1 to 10 are included
__ALLOWED_10PERC_ROUNDING_VALUES = [
    1.0,
    1.1,  # +0.1
    1.2,  # +0.1
    1.3,  # +0.1
    1.4,  # +0.1
    1.5,  # +0.1
    1.6,  # +0.1
    1.8,  # +0.2
    2.0,  # +0.2
    2.2,  # +0.2
    2.4,  # +0.2
    2.7,  # +0.3
    3.0,  # +0.3
    3.3,  # +0.3
    3.6,  # +0.3
    4.0,  # +0.4
    4.5,  # +0.5
    5.0,  # +0.5
    5.5,  # +0.5
    6.0,  # +0.5
    6.5,  # +0.5
    7.0,  # +0.5
    7.5,  # +0.5
    8.0,  # +0.5
    9.0,  # +1.0
    10.0,  # +1.0
]


def require_supported_rounding_mode(mode: RoundingMode | None, *, allows_none: bool = False) -> None:
    """Check that `mode` is a supported rounding mode.

    Args:
        mode: The rounding mode to check.
        allows_none: Whether the caller also accepts None, which stands for no rounding.

    Raises:
        ValueError: If `mode` is not supported. The message lists the supported values.
    """
    supported_modes = get_args(RoundingMode)
    if allows_none:
        supported_modes = (*supported_modes, None)
    if mode not in supported_modes:
        raise ValueError(f"unknown rounding mode {mode!r}: it must be one of {', '.join(map(repr, supported_modes))}")


def round_number(value: float, mode: RoundingMode | None) -> float:
    """Return the number, rounded in the given mode.

    - None: the number itself
    - "nearest_int": the nearest whole number
    - "10%": the closest of the values in `__ALLOWED_10PERC_ROUNDING_VALUES`, multiplied by a power of 10. The
      closest value is the one whose ratio to the number is closest to 1.

    Raises:
        ValueError: If `mode` is neither None nor a supported rounding mode.
    """
    require_supported_rounding_mode(mode, allows_none=True)
    if mode is None:
        return value

    match mode:
        case "nearest_int":
            return round(value, 0)
        case "10%":
            if value == 0:
                return 0
            if value < 0:
                return -round_number(-value, mode)
            if 1.0 <= value <= 10.0:
                return _round_to_log_nearest(value, __ALLOWED_10PERC_ROUNDING_VALUES)
            scale = 10 ** math.floor(math.log10(value))
            return scale * round_number(value / scale, mode)


def _round_to_log_nearest(value: float, candidate_values: list[float]) -> float:
    """Return the candidate whose logarithm is closest to that of the value.

    This is the candidate whose ratio to the value is closest to 1, where a ratio of 2 is as far from 1 as a
    ratio of 1/2. All numbers must be positive.
    """
    log_value = math.log(value)
    return min(candidate_values, key=lambda cand: abs(math.log(cand) - log_value))
