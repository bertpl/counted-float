"""This module reads the JSON data files that ship with the package.

- The **source files** hold the raw data: 1 file per CPU and origin, with either benchmark results or
  published instruction latencies. A source file's key is its path below the source folder, with dots
  between the parts and without the extension: 'arm.v8_x.benchmarks.apple_m1_github_actions'.
- The **precomputed file** holds averages that were derived from the source files. After a change to a
  source file, regenerate it with `make precompute-weights`.

Every JSON file below the source folder is read as a source file, so derived files lie outside it.
"""

from __future__ import annotations

import json
from functools import cache
from importlib.resources import files
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from counted_float._core.models import FlopsBenchmarkResults, FlopWeights, InstructionLatencies

if TYPE_CHECKING:
    from importlib.resources.abc import Traversable

DATA_PACKAGE = "counted_float.data"
SOURCES_DIR = "sources"
PRECOMPUTED_DIR = "precomputed"
PRECOMPUTED_WEIGHTS_FILE = "consensus_flop_weights.json"

# The 2 schemas share no field, so pydantic selects the right one by itself, and the error for a file
# that matches neither says what failed in each.
_SOURCE_FILE_ADAPTER: TypeAdapter[FlopsBenchmarkResults | InstructionLatencies] = TypeAdapter(
    FlopsBenchmarkResults | InstructionLatencies
)


# ==================================================================================================
#  Source files
# ==================================================================================================
def read_source_flop_weights_dict(key_filter: str = "") -> dict[str, FlopWeights]:
    """Return the flop weights of every source file whose key contains `key_filter`, by key."""
    return {
        key: _SOURCE_FILE_ADAPTER.validate_json(json_str).flop_weights()
        for key, json_str in read_source_files().items()
        if key_filter in key
    }


def read_source_benchmarks() -> dict[str, FlopsBenchmarkResults]:
    """Return the results in every source file that holds a benchmark, by key."""
    return {
        key: FlopsBenchmarkResults.model_validate_json(json_str)
        for key, json_str in read_source_files().items()
        if "benchmark" in key
    }


def read_source_files() -> dict[str, str]:
    """Return the JSON text of every source file, by key."""
    return _read_json_files(files(DATA_PACKAGE) / SOURCES_DIR)


def _read_json_files(folder: Traversable) -> dict[str, str]:
    """Return the text of every JSON file at any depth below `folder`, by key."""
    json_str_by_key = {}
    for entry in folder.iterdir():
        if entry.is_dir():
            for sub_key, json_str in _read_json_files(entry).items():
                json_str_by_key[f"{entry.name}.{sub_key}"] = json_str
        elif entry.is_file() and entry.name.endswith(".json"):
            # the package may be installed as a zip file, so `entry` is a Traversable and not always a
            # pathlib.Path; a Traversable has no `stem`
            json_str_by_key[entry.name.removesuffix(".json")] = entry.read_text(encoding="utf-8")
    return json_str_by_key


# ==================================================================================================
#  Precomputed file
# ==================================================================================================
def read_precomputed_flop_weights_dict() -> dict[str, FlopWeights]:
    """Return the precomputed weights, by key filter.

    The weights are unrounded, so that 1 stored entry serves every rounding mode. Every call returns
    fresh copies, so changing them does not affect later calls.
    """
    return {
        key_filter: weights.model_copy(deep=True)
        for key_filter, weights in _read_precomputed_flop_weights_dict_cached().items()
    }


@cache
def _read_precomputed_flop_weights_dict_cached() -> dict[str, FlopWeights]:
    """Return the precomputed weights as the same objects on every call, so the caller has to copy them."""
    path = files(DATA_PACKAGE) / PRECOMPUTED_DIR / PRECOMPUTED_WEIGHTS_FILE
    weights_by_key_filter: dict[str, dict[str, float | None]] = json.loads(path.read_text(encoding="utf-8"))
    # validation, unlike direct construction, turns the stored names into flop types and null into NaN
    return {
        key_filter: FlopWeights.model_validate({"weights": weights})
        for key_filter, weights in weights_by_key_filter.items()
    }
