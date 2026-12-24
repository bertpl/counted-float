import json
from functools import cache
from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import cast

from pydantic import TypeAdapter

from counted_float._core.models import (
    FlopsBenchmarkResults,
    FlopWeights,
    InstructionLatencies,
)
from counted_float._core.utils import RoundingMode, require_supported_rounding_mode

from .weights_tree_view import FlopWeightsTreeView

DATA_PACKAGE = "counted_float.data"

# The source tree is crawled for every .json it contains, so it holds nothing but sources: derived
# artifacts live in sibling folders under the data package, out of the crawler's reach.
SOURCES_DIR = "sources"
PRECOMPUTED_DIR = "precomputed"
PRECOMPUTED_WEIGHTS_FILE = "consensus_flop_weights.json"


# a source tree is str-keyed all the way down: each level maps a name to either a deeper level or a
# leaf FlopWeights. Recursive so the isinstance-driven descent below type-checks against itself.
NestedFlopWeights = dict[str, "NestedFlopWeights | FlopWeights"]

# Every source file is one of these two shapes. Their field sets are disjoint, so pydantic's
# smart union resolves them on its own, and a file matching neither raises an error naming what
# failed in each branch — which a try-each-class loop can only approximate.
_SourceFile = FlopsBenchmarkResults | InstructionLatencies
_SOURCE_FILE_ADAPTER: TypeAdapter[_SourceFile] = TypeAdapter(_SourceFile)


def _data_sources_root() -> Traversable:
    """Return the root of the built-in source data tree; source keys are relative to it."""
    return files(DATA_PACKAGE) / SOURCES_DIR


def _precomputed_weights_file() -> Traversable:
    """Return the shipped file holding aggregates already derived from the source tree."""
    return files(DATA_PACKAGE) / PRECOMPUTED_DIR / PRECOMPUTED_WEIGHTS_FILE


# ==================================================================================================
#  Main accessor class
# ==================================================================================================
class BuiltInData:
    """A class that provides access to built-in data for the counted_float package."""

    # --------------------------------------------------------------------------
    #  FlopWeights
    # --------------------------------------------------------------------------
    @classmethod
    def get_flop_weights(cls, key_filter: str = "") -> FlopWeights:
        """Return averaged FlopWeights over all FlopWeights from get_flop_weights_dict for the provided key_filter.

        Averaging happens one key-level at a time, which implicitly defines a recursive weighting scheme. At every level
        of aggregation, an attempt is made to impute missing data (if any) to avoid biasing the average towards entries
        with more complete data.

        The aggregation parses every source file, so results for the most-used key filters ship
        precomputed and are read from disk instead; any other filter is aggregated on the spot. The
        two paths agree by construction — the shipped values are this method's own output, and a
        test re-derives them to keep it that way.
        """
        cached = _precomputed_flop_weights().get(key_filter)
        if cached is not None:
            return cached.model_copy(deep=True)  # callers may mutate what they get; the cache is shared
        else:
            return _aggregate_flop_weights_from_sources(key_filter)

    @classmethod
    def get_flop_weights_dict(cls, key_filter: str = "") -> dict[str, FlopWeights]:
        """Get the built-in flop weights data as a dict mapping key -> FlopWeights.

        Keys are .-separated values indicating the path + filename of the source data file, e.g.:
            'arm.v8_x.benchmarks.apple_m1_github_actions'
            'x86.intel.2023_redwood_cove_ultra_1.other.specs_intel'
            ...

        Args:
            key_filter: If non-empty, only include entries whose keys contain this substring.

        Returns:
            A dictionary mapping each source key to the FlopWeights of that source file.
        """
        return {
            key: _construct_flop_weights_from_json_str(json_str)
            for key, json_str in _load_json_files_as_dict(_data_sources_root()).items()
            if key_filter in key
        }

    # --------------------------------------------------------------------------
    #  Benchmarks
    # --------------------------------------------------------------------------
    @classmethod
    def benchmarks(cls) -> dict[str, FlopsBenchmarkResults]:
        return {
            key: FlopsBenchmarkResults.model_validate_json(json_str)
            for key, json_str in _load_json_files_as_dict(_data_sources_root()).items()
            if "benchmark" in key
        }

    # --------------------------------------------------------------------------
    #  Visualization
    # --------------------------------------------------------------------------
    @classmethod
    def show(cls, key_filter: str = "") -> None:
        """Show the flop weights of all built-in data, or only of the entries whose keys contain key_filter.

        Raises:
            ValueError: If no built-in data matches the given key_filter.
        """
        fw_nested_dict = _flat_to_nested_dict(_get_nonempty_flop_weights_dict(key_filter))
        tree_view = FlopWeightsTreeView.from_nested_dict(name="ALL", nested_dict=fw_nested_dict)
        tree_view.show()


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


# ==================================================================================================
#  Utilities
# ==================================================================================================
def _get_nonempty_flop_weights_dict(key_filter: str) -> dict[str, FlopWeights]:
    """Return the flop weights whose source keys contain key_filter, or raise a ValueError if no key does."""
    flat_flop_weights_dict = BuiltInData.get_flop_weights_dict(key_filter)
    if not flat_flop_weights_dict:
        raise ValueError(f"No built-in flop weights found for key_filter='{key_filter}'")
    return flat_flop_weights_dict


def _aggregate_flop_weights_from_sources(key_filter: str = "") -> FlopWeights:
    """Aggregate the matching source files into one FlopWeights, bypassing the precomputed cache.

    This is the real computation BuiltInData.get_flop_weights() serves from cache where it can. The
    generator that writes that cache and the test that checks it both come through here, so neither
    can be fooled by a stale file.
    """
    return _compute_nested_average_flop_weights(_flat_to_nested_dict(_get_nonempty_flop_weights_dict(key_filter)))


@cache
def _precomputed_flop_weights() -> dict[str, FlopWeights]:
    """Read the shipped aggregates: the key filter each was derived for -> its unrounded weights.

    Stored unrounded so one entry serves every rounding mode, which is applied on top by the caller.
    """
    raw: dict[str, dict[str, float | None]] = json.loads(
        _precomputed_weights_file().read_text(encoding="utf-8"),  # ty: ignore[missing-attribute] -- Path-like
    )
    # validate rather than construct: the stored form is JSON, with labels for keys and null for a
    # missing weight, which is exactly what the model's own validators already accept
    return {key_filter: FlopWeights.model_validate({"weights": weights}) for key_filter, weights in raw.items()}


def _compute_nested_average_flop_weights(nested_flop_weights_dict: NestedFlopWeights) -> FlopWeights:
    # make sure all values of the dict are FlopWeights instances
    for key, value in nested_flop_weights_dict.items():
        if isinstance(value, dict):
            nested_flop_weights_dict[key] = _compute_nested_average_flop_weights(value)

    # now we can average all FlopWeights instances
    # the loop above collapsed every dict value to FlopWeights; ty cannot track the mutation
    return FlopWeights.as_geo_mean(list(nested_flop_weights_dict.values()))  # ty: ignore[invalid-argument-type]


def _flat_to_nested_dict(flat_dict: dict[str, FlopWeights]) -> NestedFlopWeights:
    """Convert a flat dict with .-separated keys to a nested dict.

    E.g. {'a.b.c': 1, 'a.b.d': 2, 'a.e': 3} -> {'a': {'b': {'c': 1, 'd': 2}, 'e': 3}}.
    """
    nested_dict: NestedFlopWeights = {}
    for flat_key, value in flat_dict.items():
        keys = flat_key.split(".")
        d = nested_dict
        for key in keys[:-1]:
            d = cast("NestedFlopWeights", d.setdefault(key, {}))  # always a sub-dict, never a leaf
        d[keys[-1]] = value
    return nested_dict


def _load_json_files_as_dict(resource_root: Traversable) -> dict[str, str]:
    """Read all .json files recursively from the given resource root and return a dict mapping key -> json_str.

    Keys are .-separated values indicating the path + filename of the source data file.

    Example keys: 'arm.v8_x.benchmarks.apple_m1_github_actions'
                  'x86.intel.2023_redwood_cove_ultra_1.other.specs_intel'
    """
    # crawl entire folder structure
    result = {}
    for entry in resource_root.iterdir():
        if entry.is_dir():
            sub_dir_json_dict = _load_json_files_as_dict(entry)
            for key, value in sub_dir_json_dict.items():
                result[f"{entry.name}.{key}"] = value
        elif entry.is_file() and entry.name.endswith(".json"):
            result[entry.name.removesuffix(".json")] = entry.read_text(encoding="utf-8")
    return result


def _construct_flop_weights_from_json_str(json_str: str) -> FlopWeights:
    """Construct a FlopWeights instance from a JSON string.

    The JSON string can represent either...
      - FlopsBenchmarkResults
      - InstructionLatencies_<x>

    Args:
        json_str: JSON string representing either of the aforementioned data structures.

    Returns:
        FlopWeights instance extracted from the input data.
    """
    # try all supported classes, all of which have a .flop_weights property
    return _SOURCE_FILE_ADAPTER.validate_json(json_str).flop_weights()
