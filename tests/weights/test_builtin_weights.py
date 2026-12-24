import math
import re

import pytest

from counted_float._core.models import FlopsBenchmarkResults, FlopType, FlopWeights
from counted_float._core.weights import (
    BuiltInData,
    data_files,
    get_builtin_flop_weights,
    get_default_consensus_flop_weights,
)
from counted_float._core.weights.builtin_weights import aggregate_flop_weights_from_sources
from counted_float._core.weights.data_files import read_precomputed_flop_weights_by_key_filter

# A larger difference means that the precomputed file is out of date: a data change moves weights by
# ~1e-2, while platforms differ by only ~1e-13 on weights of order 1-100.
DRIFT_TOLERANCE = 1e-10

PRECOMPUTED_KEY_FILTERS = ["", "arm", "x86"]


class _OneCpuBuiltInData(BuiltInData):
    """This subclass replaces the shipped entries by 1 of its own."""

    @classmethod
    def get_flop_weights_dict(cls, key_filter=""):
        return {"my_cpu": FlopWeights(weights={FlopType.ADD: 1.0})}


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
    # The precomputed file covers the filter "", and its contents are cached. Each call must return its
    # own deep copy, because a change to a shared object would reach every later caller.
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


def test_get_flop_weights_averages_what_get_flop_weights_dict_returns(monkeypatch):
    # --- arrange ----------------------
    weights_by_key = {"a.x": FlopWeights(weights={FlopType.ADD: 2.0}), "b.x": FlopWeights(weights={FlopType.ADD: 8.0})}
    monkeypatch.setattr(BuiltInData, "get_flop_weights_dict", lambda key_filter: weights_by_key)

    # --- act --------------------------
    weights = BuiltInData.get_flop_weights("x")

    # --- assert -----------------------
    assert weights.weights[FlopType.ADD] == pytest.approx(4.0)


def test_get_flop_weights_ignores_the_get_flop_weights_dict_of_a_subclass():
    # --- act / assert -----------------
    assert _OneCpuBuiltInData.get_flop_weights("intel") == BuiltInData.get_flop_weights("intel")


# ==================================================================================================
#  Visualization
# ==================================================================================================
def test_builtin_data_show(capsys):
    # this test checks only that nothing raises and that the tree renders under its "ALL" root label
    # --- act / assert -----------------
    BuiltInData.show()
    assert re.search(r"\bALL\b", capsys.readouterr().out)
    BuiltInData.show(key_filter="amd")


def test_show_prints_what_the_get_flop_weights_dict_of_a_subclass_returns(capsys):
    # --- act --------------------------
    _OneCpuBuiltInData.show()

    # --- assert -----------------------
    labels = [line.split()[0] for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert {"ALL", "└─my_cpu"} <= set(labels)
    assert "├─arm" not in labels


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
    # the built-in data has a real weight for every flop type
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
    # The documented default is "10%", so the result without arguments must match the explicit "10%"
    # result, and differ from the unrounded one.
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
def test_the_precomputed_file_covers_exactly_the_expected_key_filters():
    # --- act / assert -----------------
    assert list(read_precomputed_flop_weights_by_key_filter()) == PRECOMPUTED_KEY_FILTERS


@pytest.mark.parametrize("key_filter", PRECOMPUTED_KEY_FILTERS)
def test_precomputed_aggregate_matches_the_derived_one(key_filter: str):
    """This test fails when the source data changed and `make precompute-weights` was not re-run."""
    # --- arrange ----------------------
    precomputed = read_precomputed_flop_weights_by_key_filter()[key_filter]

    # --- act --------------------------
    derived = aggregate_flop_weights_from_sources(key_filter)

    # --- assert -----------------------
    for flop_type in FlopType:
        stored, fresh = precomputed.weights[flop_type], derived.weights[flop_type]
        if math.isnan(fresh):
            assert math.isnan(stored), f"{key_filter or '<all>'}: {flop_type.name} is missing when derived"
        else:
            assert stored == pytest.approx(fresh, abs=DRIFT_TOLERANCE, rel=DRIFT_TOLERANCE), (
                f"{key_filter or '<all>'}: {flop_type.name} drifted -- re-run `make precompute-weights`"
            )


def test_aggregating_the_sources_needs_no_precomputed_file(monkeypatch):
    """Averaging the source files doesn't read the precomputed file, which is generated from that average."""
    # --- arrange ----------------------
    expected = aggregate_flop_weights_from_sources("")
    monkeypatch.setattr(data_files, "PRECOMPUTED_WEIGHTS_FILE", "no_such_file.json")
    data_files._read_precomputed_flop_weights_by_key_filter_cached.cache_clear()
    with pytest.raises(FileNotFoundError):
        BuiltInData.get_flop_weights("")

    # --- act --------------------------
    aggregate = aggregate_flop_weights_from_sources("")

    # --- assert -----------------------
    assert aggregate == expected


def test_precomputed_aggregates_are_stored_unrounded():
    """The stored averages are unrounded, because a rounded one would serve only 1 rounding mode."""
    # --- arrange / act ----------------
    precomputed = read_precomputed_flop_weights_by_key_filter()[""]

    # --- assert -----------------------
    rounded = precomputed.round(mode="10%")
    assert precomputed.weights != rounded.weights, "stored aggregate looks pre-rounded"


@pytest.mark.parametrize("rounding_mode", [None, "nearest_int", "10%"])
def test_every_rounding_mode_is_served_from_the_stored_aggregate(rounding_mode):
    # --- act --------------------------
    weights = get_builtin_flop_weights("", rounding_mode)

    # --- assert -----------------------
    expected = aggregate_flop_weights_from_sources("")
    if rounding_mode is not None:
        expected = expected.round(mode=rounding_mode)
    for flop_type in FlopType:
        served, want = weights.weights[flop_type], expected.weights[flop_type]
        if math.isnan(want):
            assert math.isnan(served), f"{flop_type.name}: served a value where the aggregate is missing"
        else:
            assert served == pytest.approx(want, abs=DRIFT_TOLERANCE, rel=DRIFT_TOLERANCE)


def test_an_unprecomputed_filter_still_derives():
    """The weights for a filter that the precomputed file doesn't cover are averaged from the source files."""
    # --- act --------------------------
    weights = get_builtin_flop_weights("intel", rounding_mode=None)

    # --- assert -----------------------
    assert "intel" not in read_precomputed_flop_weights_by_key_filter()
    assert weights.weights[FlopType.ADD] == pytest.approx(1.0, abs=DRIFT_TOLERANCE)
