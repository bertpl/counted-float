from functools import cache

from counted_float._core.counting.builtin_data import BuiltInData
from counted_float._core.models import FlopWeights
from counted_float._core.utils import RoundingMode, require_supported_rounding_mode


# ==================================================================================================
#  Public accessors
# ==================================================================================================
def get_default_consensus_flop_weights(rounding_mode: RoundingMode | None = "10%") -> FlopWeights:
    """Get the default CONSENSUS flop weights.

    The weights are the geo-mean of the unrounded empirical and theoretical weights. That geo-mean is then
    rounded according to `rounding_mode` (see `FlopWeights.round`), unless `rounding_mode` is None.
    Returns a fresh copy; mutating it does not affect later calls.

    Raises:
        ValueError: If `rounding_mode` is neither None nor a supported mode.
    """
    return get_builtin_flop_weights(key_filter="", rounding_mode=rounding_mode)


def get_builtin_flop_weights(
    key_filter: str = "",
    rounding_mode: RoundingMode | None = "10%",
) -> FlopWeights:
    """Get built-in flop weights estimated from built-in benchmark results and/or instruction latency analyses.

    Args:
        key_filter: If non-empty, only include entries whose keys contain this substring.
            E.g. "benchmarks" to only include benchmark results, or "x86" to only include
            x86-related flop weights.
        rounding_mode: Which rounding to apply to the resulting weights (see `FlopWeights.round`), or
            None to leave them unrounded.

    Returns:
        A FlopWeights instance computed as the (hierarchical) geo-mean of all matching built-in
        data. A fresh copy on every call; mutating it does not corrupt the underlying cache.

    Raises:
        ValueError: If no built-in data matches the given key_filter, or if `rounding_mode` is neither None
            nor a supported mode.
    """
    # checked here, because `FlopWeights.round` doesn't accept None and wouldn't name it in its message
    require_supported_rounding_mode(rounding_mode, allows_none=True)
    return _get_builtin_flop_weights_cached(key_filter, rounding_mode).model_copy(deep=True)


@cache
def _get_builtin_flop_weights_cached(
    key_filter: str,
    rounding_mode: RoundingMode | None,
) -> FlopWeights:
    weights = BuiltInData.get_flop_weights(key_filter=key_filter)
    if rounding_mode is not None:
        return weights.round(mode=rounding_mode)
    else:
        return weights
