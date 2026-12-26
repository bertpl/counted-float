"""This module reads the CPU frequency of this machine.

The functions return None if psutil gives no frequency, or if reading the frequency raises one of the errors that
`_get_psutil_cpu_freq_attribute_mhz` catches.
"""

import math


# ==================================================================================================
#  CPU frequencies
# ==================================================================================================
def get_cpu_frequency_mhz_min() -> float | None:
    """Return the lowest CPU frequency in MHz, or None if psutil gives none."""
    return _get_psutil_cpu_freq_attribute_mhz("min")


def get_cpu_frequency_mhz_max() -> float | None:
    """Return the highest CPU frequency in MHz, or None if psutil gives none."""
    return _get_psutil_cpu_freq_attribute_mhz("max")


def get_cpu_frequency_mhz_current() -> float | None:
    """Return the current CPU frequency in MHz, or None if psutil gives none."""
    return _get_psutil_cpu_freq_attribute_mhz("current")


# ==================================================================================================
#  Helpers
# ==================================================================================================
def _get_psutil_cpu_freq_attribute_mhz(att_name: str) -> float | None:
    """Return an attribute of `psutil.cpu_freq()` in MHz, or None if it can't be read or is not positive.

    psutil doesn't return MHz on every machine. A value outside the range from about 63 MHz to 63 GHz is
    therefore multiplied or divided by 1000 until it lies within that range.
    """
    import psutil

    try:
        value = getattr(psutil.cpu_freq(), att_name)
    except (AttributeError, OSError, RuntimeError):
        # - AttributeError: psutil has no `cpu_freq` on this platform, or its result lacks the attribute.
        # - OSError: psutil can't read a file that holds the frequency, or a system call of psutil fails. The system
        #   call fails with psutil 5.9.4 on a Mac with an Apple chip.
        # - RuntimeError: psutil finds no frequency. On Linux, psutil raises NotImplementedError in that case, which
        #   is a subclass of RuntimeError.
        value = 0.0

    if (value is None) or (value <= 0.0):
        return None
    valid_range_min_mhz = 2000 / math.sqrt(1000)  # ~ 63 MHz
    valid_range_max_mhz = 2000 * math.sqrt(1000)  # ~ 63 GHz
    while value < valid_range_min_mhz:
        value *= 1000.0
    while value > valid_range_max_mhz:
        value /= 1000.0
    return value
