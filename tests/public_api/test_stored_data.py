"""These tests check that pickles and JSON written by version 2.8.0 still load, and that JSON is still written the same.

`written_by_2_8_0.json` holds what version 2.8.0 wrote for each object in `EXAMPLES`:

- its pickles, as base64 text, keyed by pickle protocol number;
- its JSON text, if the object is a pydantic model.

To add an example, install 2.8.0 and use that version to pickle the new object with protocols 2 and 5, and
to write the JSON text of a model with `model_dump_json(indent=4)`. Never write the file with the current
version, because that would hide a change.
"""

import base64
import json
import math
import pickle
from pathlib import Path

import pytest

from counted_float import (
    CountedFloat,
    FlopCounts,
    FlopType,
    FlopWeights,
    Quantiles,
    SystemInfo,
    UncountedOperationError,
    Verbosity,
)
from counted_float.benchmarking import FlopsBenchmarkResults
from counted_float.evaluation import CountingOverheadResults, ExcludedFlopType, PerFlopTypeOverhead

_SYSTEM_INFO = {
    "processor": {
        "description": "Example CPU",
        "architecture": "arm64",
        "n_logical_core_count": 8,
        "n_physical_core_count": None,
        "min_freq_mhz": 1000,
        "max_freq_mhz": 4000,
    },
    "os": {"platform": "macOS-15", "system": "Darwin", "release": "24.6.0", "version": "Darwin 24.6.0"},
    "python": {"version": "3.13.7", "implementation": "CPython", "compiler": "Clang 20.1.4"},
    "packages": {
        "counted_float": "2.8.0",
        "llvmlite": "0.48.0",
        "numba": "0.66.0",
        "numpy": "2.4.6",
        "psutil": "7.2.2",
        "py_cpuinfo": "9.0.0",
    },
}
_PER_FLOP_TYPE_OVERHEAD = {
    "flop_type": "ADD",
    "expression": "x + y",
    "float_time_nsec": 1.5,
    "counted_float_time_nsec": 30.0,
}
_EXCLUDED_FLOP_TYPE = {"flop_type": "F2I", "reason": "example reason"}

EXAMPLES = {
    "CountedFloat": CountedFloat(2.5),
    "FlopCounts": FlopCounts(ADD=3, MUL=2),
    "FlopType": FlopType.SQRT,
    "Verbosity": Verbosity.WARNING,
    # the other weights are missing, so they are NaN in memory and null in JSON
    "FlopWeights": FlopWeights(weights={FlopType.ADD: 1.0, FlopType.MUL: 1.25, FlopType.DIV: 4.5}),
    "Quantiles": Quantiles(q25=1.0, q50=2.0, q75=3.5),
    "SystemInfo": SystemInfo.model_validate(_SYSTEM_INFO),
    "FlopsBenchmarkResults": FlopsBenchmarkResults.model_validate(
        {
            "system": _SYSTEM_INFO,
            "benchmark_settings": {"array_size": 1000, "t_slice_target_ms": 20.0},
            "n_cycles_per_op": {"add": {"q10": 1.0, "q25": 1.25, "q50": 1.5, "q75": 2.0}},
            "estimated_flop_latencies": {"ADD": 2.0, "MUL": 3.0},
        }
    ),
    "PerFlopTypeOverhead": PerFlopTypeOverhead.model_validate(_PER_FLOP_TYPE_OVERHEAD),
    "ExcludedFlopType": ExcludedFlopType.model_validate(_EXCLUDED_FLOP_TYPE),
    "CountingOverheadResults": CountingOverheadResults.model_validate(
        {
            "per_flop_type": [_PER_FLOP_TYPE_OVERHEAD],
            "excluded_flop_types": [_EXCLUDED_FLOP_TYPE],
            "practical_workload_label": "example workload",
            "float_time_nsec": 100.0,
            "counted_float_time_nsec": 2500.0,
        }
    ),
    "UncountedOperationError": UncountedOperationError("math.ulp(x)", "not counted", "example.py:1"),
}

WRITTEN_BY_2_8_0 = json.loads(Path(__file__).with_name("written_by_2_8_0.json").read_text(encoding="utf-8"))


def _comparable_value(example: object) -> object:
    """Return a form of the example that `==` can compare, because NaN weights and exceptions never compare equal."""
    if isinstance(example, FlopWeights):
        return {flop_type: None if math.isnan(weight) else weight for flop_type, weight in example.weights.items()}
    elif isinstance(example, UncountedOperationError):
        return vars(example), example.args, str(example)
    else:
        return example


@pytest.mark.parametrize(
    ("name", "protocol"),
    [(name, protocol) for name, pickles in WRITTEN_BY_2_8_0["pickles"].items() for protocol in pickles],
)
def test_a_pickle_written_by_2_8_0_still_loads(name: str, protocol: str) -> None:
    # --- arrange ----------------------
    stored = base64.b64decode(WRITTEN_BY_2_8_0["pickles"][name][protocol])

    # --- act --------------------------
    loaded = pickle.loads(stored)  # noqa: S301 -- the pickle comes from this folder

    # --- assert -----------------------
    assert type(loaded) is type(EXAMPLES[name])
    assert _comparable_value(loaded) == _comparable_value(EXAMPLES[name])


@pytest.mark.parametrize("name", WRITTEN_BY_2_8_0["json"])
def test_json_written_by_2_8_0_still_loads(name: str) -> None:
    # --- act --------------------------
    loaded = type(EXAMPLES[name]).model_validate_json(WRITTEN_BY_2_8_0["json"][name])

    # --- assert -----------------------
    assert _comparable_value(loaded) == _comparable_value(EXAMPLES[name])


@pytest.mark.parametrize("name", WRITTEN_BY_2_8_0["json"])
def test_a_model_writes_the_same_json_as_2_8_0(name: str) -> None:
    """The JSON text is the same as in 2.8.0, with missing weights as null and flop types by name."""
    assert EXAMPLES[name].model_dump_json(indent=4) == WRITTEN_BY_2_8_0["json"][name]


def test_every_example_was_written_by_2_8_0() -> None:
    assert set(WRITTEN_BY_2_8_0["pickles"]) == set(EXAMPLES)
