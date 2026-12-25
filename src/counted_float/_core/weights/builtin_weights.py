"""This module gives access to the flop weights and benchmark results that ship with the package.

`BuiltInData` returns the unrounded data. `get_default_consensus_flop_weights` and `get_builtin_flop_weights`
return averages that are rounded by default.
"""

from functools import cache

from counted_float._core.models import FlopsBenchmarkResults, FlopWeights
from counted_float._core.utils import RoundingMode, require_supported_rounding_mode

from .data_files import (
    read_precomputed_flop_weights_by_key_filter,
    read_source_benchmarks,
    read_source_flop_weights_dict,
)
from .weights_tree import FlopWeightsTree
from .weights_tree_view import FlopWeightsTreeView


# ==================================================================================================
#  Built-in data
# ==================================================================================================
class BuiltInData:
    """This class gives access to the benchmark results in the package, and to all built-in flop weights.

    The flop weights are computed from the benchmark results and from published instruction latencies.

    Every entry has a key of dot-separated parts, such as 'arm.v8_x.benchmarks.apple_m1_github_actions'
    or 'x86.intel.2023_redwood_cove_ultra_1.other.specs_intel'. A `key_filter` selects all entries whose
    key contains it as a substring; the empty default selects every entry.
    """

    # --------------------------------------------------------------------------
    #  FlopWeights
    # --------------------------------------------------------------------------
    @classmethod
    def get_flop_weights(cls, key_filter: str = "") -> FlopWeights:
        """Return the average of all selected entries as 1 unrounded set of flop weights.

        The selected entries form a tree with 1 level per key part. The weights of each branch are the
        geometric mean of its children's weights, with missing weights imputed, and this method returns
        the weights of the root.

        A weight stays missing, which is NaN, if none of the selected entries has it. The filter "specs", for
        example, selects only published latencies, which don't cover every flop type.

        Raises:
            ValueError: If `key_filter` selects no entry.
        """
        # averaging parses every selected source file, so the most-used filters ship precomputed
        precomputed_weights = read_precomputed_flop_weights_by_key_filter().get(key_filter)
        if precomputed_weights is not None:
            return precomputed_weights
        else:
            # this function averages the entries of BuiltInData even when `cls` is a subclass, because the
            # precomputed averages also come from those entries
            return aggregate_flop_weights_from_sources(key_filter)

    @classmethod
    def get_flop_weights_dict(cls, key_filter: str = "") -> dict[str, FlopWeights]:
        """Return the flop weights of each selected entry, by key."""
        return read_source_flop_weights_dict(key_filter)

    # --------------------------------------------------------------------------
    #  Benchmarks
    # --------------------------------------------------------------------------
    @classmethod
    def benchmarks(cls) -> dict[str, FlopsBenchmarkResults]:
        """Return the full results of each entry that is a benchmark, by key."""
        return read_source_benchmarks()

    # --------------------------------------------------------------------------
    #  Visualization
    # --------------------------------------------------------------------------
    @classmethod
    def show(cls, key_filter: str = "") -> None:
        """Print the flop weights of all selected entries as a tree, with the average at each level.

        Raises:
            ValueError: If `key_filter` selects no entry.
        """
        FlopWeightsTreeView(cls._build_weights_tree(key_filter)).show()

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    @classmethod
    def _build_weights_tree(cls, key_filter: str) -> FlopWeightsTree:
        """Build the tree of all selected entries, or raise a ValueError if `key_filter` selects none."""
        weights_by_key = cls.get_flop_weights_dict(key_filter)
        if not weights_by_key:
            raise ValueError(f"No built-in flop weights found for key_filter='{key_filter}'")
        return FlopWeightsTree.from_flat_dict("ALL", weights_by_key)


# ==================================================================================================
#  Flop weights
# ==================================================================================================
def get_default_consensus_flop_weights(rounding_mode: RoundingMode | None = "10%") -> FlopWeights:
    """Get the default consensus flop weights, which are the average of all built-in data.

    These are the weights of `get_builtin_flop_weights` without a key filter.

    Args:
        rounding_mode: How to round the weights (see `FlopWeights.round`), or None for unrounded weights.

    Returns:
        A fresh copy, so changing it has no effect on later calls.

    Raises:
        ValueError: If `rounding_mode` is neither None nor a supported mode.
    """
    return get_builtin_flop_weights(key_filter="", rounding_mode=rounding_mode)


def get_builtin_flop_weights(
    key_filter: str = "",
    rounding_mode: RoundingMode | None = "10%",
) -> FlopWeights:
    """Get the average of all built-in flop weights, or of a selection of them.

    The weights come from benchmark results and from published instruction latencies.
    `BuiltInData.get_flop_weights` describes how they are averaged.

    Args:
        key_filter: Selects the entries whose key contains this text, such as "benchmarks" for all benchmark
            results, or "x86" for all x86 CPUs. An empty filter selects all entries.
        rounding_mode: How to round the weights (see `FlopWeights.round`), or None for unrounded weights.

    Returns:
        A fresh copy, so changing it has no effect on later calls.

    Raises:
        ValueError: If `key_filter` selects no entry, or if `rounding_mode` is neither None nor a supported
            mode.
    """
    # the mode is checked here, because `FlopWeights.round` doesn't accept None, and its error message
    # wouldn't list None as a supported value
    require_supported_rounding_mode(rounding_mode, allows_none=True)
    return _get_builtin_flop_weights_cached(key_filter, rounding_mode).model_copy(deep=True)


def aggregate_flop_weights_from_sources(key_filter: str) -> FlopWeights:
    """Compute the average weights from the source files, without reading the precomputed file.

    Use this function to write or check the precomputed file, because `BuiltInData.get_flop_weights`
    returns the contents of that file for every filter that the file covers.

    Raises:
        ValueError: If `key_filter` matches no source file.
    """
    return BuiltInData._build_weights_tree(key_filter).weights  # noqa: SLF001 -- a helper of this module's own class


# ==================================================================================================
#  Helpers
# ==================================================================================================
@cache
def _get_builtin_flop_weights_cached(
    key_filter: str,
    rounding_mode: RoundingMode | None,
) -> FlopWeights:
    """Return the built-in weights; equal arguments return the same object, so the caller has to copy it."""
    weights = BuiltInData.get_flop_weights(key_filter=key_filter)
    if rounding_mode is not None:
        return weights.round(mode=rounding_mode)
    else:
        return weights
