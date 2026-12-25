"""This module converts nanoseconds to clock cycles."""

# This value is used when the clock frequency of the machine can't be read. At 1000 MHz, 1 cycle takes 1 ns,
# so the "cycles" are nanoseconds, and only the ratios between them are right. The callers warn about that.
FALLBACK_CPU_FREQ_MHZ = 1000


def convert_nsecs_to_cycles(
    nsec: float, cpu_freq_mhz: float | None, fallback_freq_mhz: float = FALLBACK_CPU_FREQ_MHZ
) -> float:
    """Return how many clock cycles a duration takes.

    If `cpu_freq_mhz` is None or 0, `fallback_freq_mhz` is used, so the result is not the real number of
    cycles.
    """
    return (1e-3 * (cpu_freq_mhz or fallback_freq_mhz)) * nsec
