"""This package holds general functions for numbers, text, timing and access to numpy, which don't depend on flops."""

from .formatting import format_latency, format_time_duration
from .geo_mean import geo_mean
from .imported_numpy import get_imported_numpy
from .latency import FALLBACK_CPU_FREQ_MHZ, convert_nsecs_to_cycles
from .missing_data import impute_missing_data
from .quantile import quantile
from .rounding import RoundingMode, require_supported_rounding_mode, round_number
from .timer import Timer
