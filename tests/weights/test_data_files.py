"""These tests check the data files that ship with the package, and the functions that read them."""

import json
from importlib.resources import files

import pytest
from pydantic import ValidationError

from counted_float._core.models import FlopsBenchmarkResults, FlopType
from counted_float._core.weights import data_files
from counted_float._core.weights.data_files import (
    DATA_PACKAGE,
    PRECOMPUTED_DIR,
    PRECOMPUTED_WEIGHTS_FILE,
    SOURCES_DIR,
    _read_json_files,
    read_source_flop_weights_dict,
)

_CANONICAL_NAMES = {ft.name for ft in FlopType}


# ==================================================================================================
#  Shipped files
# ==================================================================================================
# Every dict in the shipped files that is keyed by flop type uses the names of the `FlopType` members
# as keys, because the reader accepts nothing else.


def _shipped_flop_type_keyed_dicts() -> list[tuple[str, dict]]:
    """Return (source_key, flop-type-keyed dict) for every such dict in the shipped data tree."""
    found: list[tuple[str, dict]] = []
    for key, json_str in _read_json_files(files(DATA_PACKAGE) / SOURCES_DIR).items():
        data = json.loads(json_str)
        if "estimated_flop_latencies" in data:  # benchmark files; specs key on mnemonics instead
            found.append((key, data["estimated_flop_latencies"]))
    precomputed_file = files(DATA_PACKAGE) / PRECOMPUTED_DIR / PRECOMPUTED_WEIGHTS_FILE
    precomputed = json.loads(precomputed_file.read_text(encoding="utf-8"))
    found.extend((f"precomputed[{filt!r}]", weights) for filt, weights in precomputed.items())
    return found


def test_shipped_data_files_key_on_stable_names() -> None:
    # --- act / assert -----------------
    for source_key, flop_dict in _shipped_flop_type_keyed_dicts():
        unexpected = set(flop_dict) - _CANONICAL_NAMES
        assert not unexpected, f"{source_key}: non-name keys {sorted(unexpected)} (migrate to stable names)"


def test_every_builtin_benchmark_result_still_parses() -> None:
    """Every shipped benchmark file loads as FlopsBenchmarkResults with latencies keyed by flop type."""
    # --- arrange ----------------------
    from counted_float._core.weights import BuiltInData

    # --- act / assert -----------------
    results = BuiltInData.benchmarks()
    assert results, "expected shipped benchmark results"
    for key, result in results.items():
        assert isinstance(result, FlopsBenchmarkResults)
        assert set(result.estimated_flop_latencies) <= set(FlopType), key


# ==================================================================================================
#  Reading
# ==================================================================================================
class _FakeTraversable:
    """This class stands in for a file or folder of a package installed as a zip file or frozen executable.

    It has only members that every Traversable guarantees (name / is_dir / is_file / iterdir / read_text).
    It has no `.stem`, so reading fails if the code uses that pathlib member.
    """

    def __init__(self, name, *, text=None, children=()):
        self.name = name
        self._text = text
        self._children = children

    def is_dir(self):
        return self._text is None

    def is_file(self):
        return self._text is not None

    def iterdir(self):
        return iter(self._children)

    def read_text(self, encoding="utf-8"):
        assert self._text is not None
        return self._text


def test_read_json_files_uses_only_the_traversable_contract():
    # a resource backend without pathlib's `.stem` (zip / frozen installs) must still load
    # --- arrange ----------------------
    root = _FakeTraversable(
        "sources",
        children=(
            _FakeTraversable("apple_m4_pro.json", text='{"cpu": "m4"}'),
            _FakeTraversable("notes.md", text="ignored"),
            _FakeTraversable("arm", children=(_FakeTraversable("graviton.json", text='{"cpu": "g"}'),)),
        ),
    )

    # --- act --------------------------
    result = _read_json_files(root)

    # --- assert -----------------------
    assert result == {"apple_m4_pro": '{"cpu": "m4"}', "arm.graviton": '{"cpu": "g"}'}


def test_read_source_flop_weights_dict_rejects_unknown_json(monkeypatch):
    # JSON that matches none of the supported schemas raises an error that says what failed in each of them
    # --- arrange ----------------------
    monkeypatch.setattr(data_files, "_read_json_files", lambda folder: {"my_cpu": '{"not": "a known schema"}'})

    # --- act / assert -----------------
    with pytest.raises(ValidationError) as excinfo:
        read_source_flop_weights_dict()

    assert "FlopsBenchmarkResults" in str(excinfo.value)
    assert "InstructionLatencies" in str(excinfo.value)
