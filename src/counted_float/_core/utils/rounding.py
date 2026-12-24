import math
from typing import Literal, get_args

RoundingMode = Literal["nearest_int", "10%"]

# Values below are used in the "10%" rounding mode and are chosen such...
#  - they span the range [1.0, 10.0] end-to-end
#  - they have ±10% increments
#  - deltas are monotonically increasing and are multiples of 0.1
#  - all integers are included (2.0, 3.0, ..., 9.0)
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
    """Round a floating point number according to the specified mode.

    None            -> no rounding, value is returned as is
    "nearest_int"   -> round to nearest integer
    "10%"           -> round to nearest n*10^m with n in __ALLOWED_10PERC_ROUNDING_VALUES.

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
    """Return the candidate value that is log-closest to value, assuming all are >0."""
    log_value = math.log(value)
    return min(candidate_values, key=lambda cand: abs(math.log(cand) - log_value))
