"""These tests pin the members, base classes, fields and copy behavior of the public types."""

import math
from enum import Enum

import pytest
from pydantic import BaseModel

from counted_float import (
    CountedFloat,
    FlopCountingContext,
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

FLOP_TYPE_NAMES = [
    "ABS",
    "MINUS",
    "COPYSIGN",
    "COMP",
    "RND",
    "F2I",
    "I2F",
    "ADD",
    "SUB",
    "MUL",
    "DIV",
    "FMA",
    "SQRT",
    "CBRT",
    "EXP",
    "EXP2",
    "EXP10",
    "LOG",
    "LOG2",
    "LOG10",
    "POW",
    "SIN",
    "COS",
    "TAN",
    "ASIN",
    "ACOS",
    "ATAN",
    "ATAN2",
    "HYPOT",
    "HYPOT_XARG",
    "EXPM1",
    "LOG1P",
    "FMOD",
    "REMAINDER",
    "SINH",
    "COSH",
    "TANH",
    "ASINH",
    "ACOSH",
    "ATANH",
    "DIST",
    "DIST_XARG",
    "SUMPROD",
    "SUMPROD_XELEM",
    "GAMMA",
    "LGAMMA",
    "ERF",
    "ERFC",
]


# ==================================================================================================
#  Enums
# ==================================================================================================
@pytest.mark.parametrize(
    ("enum", "members"),
    [
        (FlopType, [(name, name) for name in FLOP_TYPE_NAMES]),
        (Verbosity, [("OFF", "off"), ("WARNING", "warning"), ("INFO", "info"), ("ERROR", "error")]),
    ],
)
def test_the_members_values_and_order_of_a_public_enum(enum: type[Enum], members: list[tuple[str, str]]) -> None:
    assert [(member.name, member.value) for member in enum] == members


# ==================================================================================================
#  Classes
# ==================================================================================================
@pytest.mark.parametrize(("public_type", "base"), [(UncountedOperationError, RuntimeError), (CountedFloat, float)])
def test_the_only_base_class_of_a_public_type(public_type: type, base: type) -> None:
    assert public_type.__bases__ == (base,)


@pytest.mark.parametrize(
    ("model", "fields"),
    [
        (FlopWeights, ["weights"]),
        (Quantiles, ["q10", "q25", "q50", "q75"]),
        (SystemInfo, ["processor", "os", "python", "packages"]),
        (FlopsBenchmarkResults, ["system", "benchmark_settings", "n_cycles_per_op", "estimated_flop_latencies"]),
        (PerFlopTypeOverhead, ["flop_type", "expression", "float_time_nsec", "counted_float_time_nsec"]),
        (ExcludedFlopType, ["flop_type", "reason"]),
        (
            CountingOverheadResults,
            [
                "per_flop_type",
                "excluded_flop_types",
                "practical_workload_label",
                "float_time_nsec",
                "counted_float_time_nsec",
            ],
        ),
    ],
)
def test_the_fields_of_a_public_model(model: type[BaseModel], fields: list[str]) -> None:
    assert list(model.model_fields) == fields


@pytest.mark.parametrize(
    ("public_type", "module_name"),
    [
        (CountedFloat, "counted_float._core.counting.counted_float"),
        (FlopCounts, "counted_float._core.models.flop_counts"),
        (FlopType, "counted_float._core.models.flop_type"),
        (FlopWeights, "counted_float._core.models.flop_weights"),
        (Quantiles, "counted_float._core.models.micro_benchmark_result"),
        (SystemInfo, "counted_float._core.models.flops_benchmark_meta_data"),
        (UncountedOperationError, "counted_float._core.counting.verbosity.uncounted_operation_reports"),
        (Verbosity, "counted_float._core.counting.verbosity.levels"),
        (FlopsBenchmarkResults, "counted_float._core.models.flops_benchmark_result"),
        (CountingOverheadResults, "counted_float._core.evaluation.results"),
        (ExcludedFlopType, "counted_float._core.evaluation.results"),
        (PerFlopTypeOverhead, "counted_float._core.evaluation.results"),
    ],
)
def test_the_module_that_a_pickle_records_for_a_public_type(public_type: type, module_name: str) -> None:
    """The module path stays the same, because older versions could not load a pickle of a class that has moved."""
    assert public_type.__module__ == module_name


# ==================================================================================================
#  Comparing and copying
# ==================================================================================================
def test_flop_counts_compare_equal_but_have_no_order() -> None:
    # --- act / assert -----------------
    assert FlopCounts(ADD=1) == FlopCounts(ADD=1)
    assert FlopCounts(ADD=1) != FlopCounts(ADD=2)
    with pytest.raises(TypeError):
        _ = FlopCounts(ADD=1) < FlopCounts(ADD=2)


@pytest.mark.parametrize("is_open", [True, False])
def test_the_counts_that_a_context_returns_are_a_copy(is_open: bool) -> None:
    # --- arrange ----------------------
    context = FlopCountingContext()
    with context:
        _ = CountedFloat(1.0) + CountedFloat(2.0)

        # --- act ----------------------
        if is_open:
            context.flop_counts().ADD = 100
    if not is_open:
        context.flop_counts().ADD = 100

    # --- assert -----------------------
    assert context.flop_counts() == FlopCounts(ADD=1)


def test_a_copy_of_flop_counts_is_independent() -> None:
    # --- arrange ----------------------
    counts = FlopCounts(ADD=1)

    # --- act --------------------------
    counts.copy().ADD = 100

    # --- assert -----------------------
    assert counts == FlopCounts(ADD=1)


def test_a_missing_weight_becomes_nan() -> None:
    # --- act --------------------------
    flop_weights = FlopWeights(weights={FlopType.ADD: 1.0})

    # --- assert -----------------------
    assert list(flop_weights.weights) == [FlopType.ADD, *(t for t in FlopType if t is not FlopType.ADD)]
    assert all(math.isnan(weight) for flop_type, weight in flop_weights.weights.items() if flop_type != FlopType.ADD)
