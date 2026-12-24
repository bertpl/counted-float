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
    _read_json_files,
    read_source_files,
    read_source_flop_weights,
)

_CANONICAL_NAMES = {ft.name for ft in FlopType}


# ==================================================================================================
#  Shipped files
# ==================================================================================================
# These guard the label->name key migration: every serialized FlopType-keyed dict in the source tree
# and the precomputed aggregate keys on the stable member name, and all of them parse — the reader
# accepts nothing else (legacy label keys raise; pre-2.0.0 files must be regenerated).


def _shipped_flop_type_keyed_dicts() -> list[tuple[str, dict]]:
    """Return (source_key, flop-type-keyed dict) for every such dict in the shipped data tree."""
    found: list[tuple[str, dict]] = []
    for key, json_str in read_source_files().items():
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
    """Sanity: the migrated benchmark files load as FlopsBenchmarkResults with name-keyed latencies."""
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
    """Stand-in for a zip/frozen-backed importlib.resources Traversable.

    Exposes only the guaranteed contract (name / is_dir / is_file / iterdir / read_text) and
    deliberately no `.stem`, so the loader is pinned to the pathlib-free Traversable surface.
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


def test_read_source_flop_weights_rejects_unknown_json(monkeypatch):
    # JSON matching none of the supported schemas raises rather than degrading silently, and the
    # error says what failed in each of them rather than only that nothing matched
    # --- arrange ----------------------
    monkeypatch.setattr(data_files, "read_source_files", lambda: {"my_cpu": '{"not": "a known schema"}'})

    # --- act / assert -----------------
    with pytest.raises(ValidationError) as excinfo:
        read_source_flop_weights()

    assert "FlopsBenchmarkResults" in str(excinfo.value)
    assert "InstructionLatencies" in str(excinfo.value)
