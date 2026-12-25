import math

import pytest

from counted_float._core.benchmarking.flops.latency_estimation import (
    LATENCY_FORMULAS,
    MIN_LATENCY_ADD_FRACTION,
    estimate_flop_latencies,
    floor_latencies,
)
from counted_float._core.models import FlopsBenchmarkType, FlopType, FlopWeights


# ==================================================================================================
#  estimate_flop_latencies
# ==================================================================================================
def test_every_flop_type_except_f2i_and_i2f_has_a_formula():
    """Only F2I and I2F, which no probe measures, have no latency formula."""
    # --- act / assert -----------------
    assert set(FlopType) - set(LATENCY_FORMULAS) == {FlopType.F2I, FlopType.I2F}


def test_estimate_flop_latencies_raises_low_latencies_to_the_minimum():
    """Every latency below the minimum is raised to it, and the ADD latency keeps its value."""
    # --- arrange ----------------------
    q10s = dict.fromkeys(FlopsBenchmarkType, 1.0) | {FlopsBenchmarkType.ADD_ADD: 3.0}

    # --- act --------------------------
    latencies = estimate_flop_latencies(q10s)

    # --- assert -----------------------
    assert latencies == dict.fromkeys(LATENCY_FORMULAS, MIN_LATENCY_ADD_FRACTION * 2.0) | {FlopType.ADD: 2.0}


# ==================================================================================================
#  floor_latencies
# ==================================================================================================
def _latencies(overrides: dict[FlopType, float]) -> dict[FlopType, float]:
    """Build a full latency dict with plausible defaults, then apply overrides."""
    latencies = dict.fromkeys(FlopType, 5.0)
    latencies.update(overrides)
    return latencies


def test_floor_latencies_leaves_genuine_values_untouched():
    # --- arrange ----------------------
    latencies = _latencies({FlopType.ABS: 2.0, FlopType.POW: 150.0})

    # --- act --------------------------
    floored = floor_latencies(latencies)

    # --- assert -----------------------
    assert floored == latencies


@pytest.mark.parametrize("bad_value", [0.0, -0.3, -100.0])
def test_floor_latencies_clamps_non_positive_values(bad_value: float):
    # --- arrange ----------------------
    latencies = _latencies({FlopType.ABS: bad_value})

    # --- act --------------------------
    floored = floor_latencies(latencies)

    # --- assert -----------------------
    assert floored[FlopType.ABS] == MIN_LATENCY_ADD_FRACTION * latencies[FlopType.ADD]
    assert all(v > 0 for v in floored.values())


def test_floor_latencies_survives_non_positive_add():
    # --- arrange ----------------------
    latencies = _latencies({FlopType.ADD: -1.0, FlopType.ABS: -2.0})

    # --- act --------------------------
    floored = floor_latencies(latencies)

    # --- assert -----------------------
    assert all(v > 0 for v in floored.values())


def test_floored_latencies_yield_finite_positive_weights():
    # --- arrange ----------------------
    latencies = _latencies({FlopType.ABS: -0.5, FlopType.MINUS: 0.0})

    # --- act --------------------------
    weights = FlopWeights.from_abs_flop_costs(floor_latencies(latencies))

    # --- assert -----------------------
    assert all(math.isfinite(w) and w > 0 for w in weights.weights.values())
