"""This module formats durations and numbers of clock cycles for printing."""


# ==================================================================================================
#  Durations
# ==================================================================================================
def format_time_duration(nsec: float) -> str:
    """Format a duration in ns, µs, ms or s; all texts have the same width up to 9999.99 s."""
    if nsec < 1e3:
        return _format_nsec_as_ns(nsec)
    elif nsec < 1e6:
        return _format_nsec_as_us(nsec)
    elif nsec < 1e9:
        return _format_nsec_as_ms(nsec)
    else:
        return _format_nsec_as_s(nsec) + " "  # the space makes the text as wide as the others


def _format_nsec_as_ns(nsec: float) -> str:
    """Format a duration in nanoseconds."""
    return f"{nsec:7.2f} ns"


def _format_nsec_as_us(nsec: float) -> str:
    """Format a duration in microseconds."""
    return f"{nsec / 1e3:7.2f} µs"


def _format_nsec_as_ms(nsec: float) -> str:
    """Format a duration in milliseconds."""
    return f"{nsec / 1e6:7.2f} ms"


def _format_nsec_as_s(nsec: float) -> str:
    """Format a duration in seconds."""
    return f"{nsec / 1e9:7.2f} s"


# ==================================================================================================
#  Clock cycles
# ==================================================================================================
def format_latency(n_cycles: float) -> str:
    """Format a number of clock cycles with about 3 digits, and K for thousands or M for millions."""
    if round(n_cycles, 2) < 10:
        return f" {n_cycles:4.2f} cpu cycles"
    elif round(n_cycles, 1) < 100:
        return f" {n_cycles:4.1f} cpu cycles"
    elif round(n_cycles, 0) < 1_000:
        return f" {n_cycles:4.0f} cpu cycles"
    elif round(n_cycles, -1) < 10_000:
        return f"{n_cycles / 1e3:4.2f}K cpu cycles"
    elif round(n_cycles, -2) < 100_000:
        return f"{n_cycles / 1e3:4.1f}K cpu cycles"
    elif round(n_cycles, -3) < 1_000_000:
        return f"{n_cycles / 1e3:4.0f}K cpu cycles"
    else:
        return f"{n_cycles / 1e6:4.2f}M cpu cycles"
