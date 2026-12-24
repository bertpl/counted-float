import math
import re

import pytest
from pydantic import ValidationError

from counted_float._core.models import FlopsBenchmarkResults, FlopType, FlopWeights
from counted_float._core.weights import BuiltInData, get_builtin_flop_weights, get_default_consensus_flop_weights
from counted_float._core.weights.builtin_weights import (
    _aggregate_flop_weights_from_sources,
    _construct_flop_weights_from_json_str,
    _flat_to_nested_dict,
    _load_json_files_as_dict,
    _precomputed_flop_weights,
)
from counted_float._core.weights.weights_tree_view import FlopWeightsTreeView

# far below any real drift (a data change moves weights by ~1e-2), far above float noise across
# platforms (~1e-13 on weights of order 1-100), so this separates "stale" from "different runner"
DRIFT_TOLERANCE = 1e-10


# ==================================================================================================
#  Built-in benchmarks
# ==================================================================================================
def test_builtin_data_benchmarks():
    # --- act --------------------------
    result = BuiltInData.benchmarks()

    # --- assert -----------------------
    assert all(isinstance(v, FlopsBenchmarkResults) for v in result.values())
    assert len(result) == 21  # update as we add data


# ==================================================================================================
#  FlopWeights
# ==================================================================================================
@pytest.mark.parametrize("key_filter", [".", "benchmark", "specs", "analysis", "arm", "x86"])
def test_builtin_data_get_flop_weights(key_filter: str):
    # --- act --------------------------
    result = BuiltInData.get_flop_weights(key_filter=key_filter)

    # --- assert -----------------------
    assert isinstance(result, FlopWeights)


def test_get_flop_weights_returns_independent_copies_per_call():
    # "" is a precomputed cache key, so this exercises the cache-hit model_copy(deep=True) path:
    # each call must hand back a distinct deep copy. A shared reference would let one caller's
    # mutation corrupt the process-wide cache and every later caller.
    # --- arrange ----------------------
    first = BuiltInData.get_flop_weights(key_filter="")
    second = BuiltInData.get_flop_weights(key_filter="")

    # --- act --------------------------
    first.weights[FlopType.ADD] = -999.0  # mutate one copy

    # --- assert -----------------------
    assert first is not second  # distinct objects...
    assert second.weights[FlopType.ADD] != -999.0  # ...the sibling copy is untouched...
    assert BuiltInData.get_flop_weights(key_filter="").weights[FlopType.ADD] != -999.0  # ...and so is the cache


@pytest.mark.parametrize("method", [BuiltInData.get_flop_weights, BuiltInData.show])
def test_a_key_filter_without_matches_raises(method):
    # --- act / assert -----------------
    with pytest.raises(ValueError, match=r"^No built-in flop weights found for key_filter='my_kitchen_sink'$"):
        method(key_filter="my_kitchen_sink")


@pytest.mark.parametrize(
    ("key_filter", "n_expected"),
    [
        (".", 49),
        ("benchmark", 21),
        ("analysis", 12),
        ("specs", 16),
        ("arm", 20),
        ("x86", 29),
    ],
)
def test_builtin_data_get_flop_weights_dict(key_filter: str, n_expected: int):
    # --- arrange ----------------------
    full_dict = BuiltInData.get_flop_weights_dict()

    # --- act --------------------------
    results = BuiltInData.get_flop_weights_dict(key_filter=key_filter)

    # --- assert -----------------------
    assert len(results) == n_expected
    assert all(key in full_dict for key in results)


# ==================================================================================================
#  Visualization
# ==================================================================================================
def test_built_in_data_show(capsys):
    # minimalistic test: no exceptions, and the tree renders under its "ALL" root label
    BuiltInData.show()
    assert re.search(r"\bALL\b", capsys.readouterr().out)
    BuiltInData.show(key_filter="amd")


# ==================================================================================================
#  Public accessors
# ==================================================================================================
@pytest.mark.parametrize("rounding_mode", [None, "nearest_int", "10%"])
def test_default_flop_weights(rounding_mode: str | None):
    # --- act --------------------------
    flop_weights = get_default_consensus_flop_weights(rounding_mode=rounding_mode)

    # --- assert -----------------------
    assert isinstance(flop_weights, FlopWeights)
    assert all(isinstance(v, int | float) for v in flop_weights.weights.values())
    # the re-collected dataset ships a real weight for every measured flop type
    assert not any(math.isnan(w) for w in flop_weights.weights.values())


@pytest.mark.parametrize("rounding_mode", ["nearest_int", "10%"])
def test_default_flop_weights_rounding(rounding_mode: str):
    # --- act --------------------------
    unrounded = get_default_consensus_flop_weights(rounding_mode=None)
    rounded = get_default_consensus_flop_weights(rounding_mode=rounding_mode)

    # --- assert -----------------------
    assert rounded.weights == unrounded.round(rounding_mode).weights


@pytest.mark.parametrize("getter", [get_builtin_flop_weights, get_default_consensus_flop_weights])
def test_default_rounding_mode_is_ten_percent(getter):
    # the documented public default is "10%"; every other test passes rounding_mode explicitly, so
    # a changed default would slip through. Pin it: the no-arg result must match the explicit "10%"
    # result (which also rules out a nearest_int default) and differ from the unrounded (None) one.
    # --- act --------------------------
    default = getter()
    explicit_ten_percent = getter(rounding_mode="10%")
    unrounded = getter(rounding_mode=None)

    # --- assert -----------------------
    assert default.weights == explicit_ten_percent.weights  # default rounds the "10%" way...
    assert default.weights != unrounded.weights  # ...and is not the unrounded default


@pytest.mark.parametrize("getter", [get_builtin_flop_weights, get_default_consensus_flop_weights])
def test_an_unknown_rounding_mode_raises(getter):
    # --- act / assert -----------------
    with pytest.raises(
        ValueError, match=r"unknown rounding mode 'nearest': it must be one of 'nearest_int', '10%', None$"
    ):
        getter(rounding_mode="nearest")


@pytest.mark.parametrize("getter", [get_builtin_flop_weights, get_default_consensus_flop_weights])
def test_builtin_flop_weight_getters_return_defensive_copies(getter):
    # --- act --------------------------
    flop_weights = getter()
    flop_weights.weights[FlopType.ADD] = -12345.0  # mutate the returned object

    # --- assert -----------------------
    assert getter().weights[FlopType.ADD] != -12345.0


# ==================================================================================================
#  Precomputed weights
# ==================================================================================================
@pytest.mark.parametrize("key_filter", ["", "arm", "x86"])
def test_precomputed_aggregate_matches_the_derived_one(key_filter: str):
    """Fails when the source data changed and `make precompute-weights` was not re-run."""
    # --- arrange ----------------------
    precomputed = _precomputed_flop_weights()[key_filter]

    # --- act --------------------------
    derived = _aggregate_flop_weights_from_sources(key_filter)  # straight from the source tree

    # --- assert -----------------------
    for flop_type in FlopType:
        stored, fresh = precomputed.weights[flop_type], derived.weights[flop_type]
        if math.isnan(fresh):
            assert math.isnan(stored), f"{key_filter or '<all>'}: {flop_type.name} is missing when derived"
        else:
            assert stored == pytest.approx(fresh, abs=DRIFT_TOLERANCE, rel=DRIFT_TOLERANCE), (
                f"{key_filter or '<all>'}: {flop_type.name} drifted -- re-run `make precompute-weights`"
            )


def test_precomputed_aggregates_are_stored_unrounded():
    """Storing them rounded would pin the cache to one rounding mode; every other mode wants these raw."""
    # --- arrange / act ----------------
    precomputed = _precomputed_flop_weights()[""]

    # --- assert -----------------------
    rounded = precomputed.round(mode="10%")
    assert precomputed.weights != rounded.weights, "stored aggregate looks pre-rounded"


@pytest.mark.parametrize("rounding_mode", [None, "nearest_int", "10%"])
def test_every_rounding_mode_is_served_from_the_stored_aggregate(rounding_mode):
    # --- act --------------------------
    weights = get_builtin_flop_weights("", rounding_mode)

    # --- assert -----------------------
    expected = _aggregate_flop_weights_from_sources("")
    if rounding_mode is not None:
        expected = expected.round(mode=rounding_mode)
    for flop_type in FlopType:
        served, want = weights.weights[flop_type], expected.weights[flop_type]
        if math.isnan(want):
            assert math.isnan(served), f"{flop_type.name}: served a value where the aggregate is missing"
        else:
            assert served == pytest.approx(want, abs=DRIFT_TOLERANCE, rel=DRIFT_TOLERANCE)


def test_an_unprecomputed_filter_still_derives():
    """Filters nobody precomputed must fall through to the source tree, not fail."""
    # --- act --------------------------
    weights = get_builtin_flop_weights("intel", rounding_mode=None)

    # --- assert -----------------------
    assert "intel" not in _precomputed_flop_weights()
    assert weights.weights[FlopType.ADD] == pytest.approx(1.0, abs=DRIFT_TOLERANCE)


# ==================================================================================================
#  Helpers
# ==================================================================================================
def test_builtin_data_flat_to_nested_dict():
    # --- arrange ----------------------
    flat_dict = {
        "a.b.c": 1,
        "a.b.d": 2,
        "a.e": 3,
        "f": 4,
    }
    expected_nested_dict = {
        "a": {
            "b": {
                "c": 1,
                "d": 2,
            },
            "e": 3,
        },
        "f": 4,
    }

    # --- act --------------------------
    nested_dict = _flat_to_nested_dict(flat_dict)

    # --- assert -----------------------
    assert nested_dict == expected_nested_dict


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


def test_load_json_files_as_dict_uses_only_the_traversable_contract():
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
    result = _load_json_files_as_dict(root)

    # --- assert -----------------------
    assert result == {"apple_m4_pro": '{"cpu": "m4"}', "arm.graviton": '{"cpu": "g"}'}


def test_construct_flop_weights_rejects_unknown_json():
    # JSON matching none of the supported schemas raises rather than degrading silently, and the
    # error says what failed in each of them rather than only that nothing matched
    # --- act / assert -----------------
    with pytest.raises(ValidationError) as excinfo:
        _construct_flop_weights_from_json_str('{"not": "a known schema"}')

    assert "FlopsBenchmarkResults" in str(excinfo.value)
    assert "InstructionLatencies" in str(excinfo.value)


def test_show_renders_integer_weights():
    # nearest-int rounding yields int weights; the tree renderer must format those as plain integers
    # --- arrange ----------------------
    int_weights = BuiltInData.get_flop_weights(key_filter=".").round("nearest_int")
    tree = FlopWeightsTreeView.from_nested_dict(name="ALL", nested_dict={"cpus": int_weights})

    # --- act / assert -----------------
    # This call must not raise.
    tree.show()
