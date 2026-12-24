"""These tests pin the names that each public module exports."""

import importlib

import pytest


@pytest.mark.parametrize(
    ("module_name", "exported_names"),
    [
        (
            "counted_float",
            {
                "BuiltInData",
                "CountedFloat",
                "FlopCountingContext",
                "FlopCounts",
                "FlopType",
                "FlopWeights",
                "PauseFlopCounting",
                "Quantiles",
                "SystemInfo",
                "UncountedOperationError",
                "Verbosity",
                "__version__",
                "config",
            },
        ),
        (
            "counted_float.config",
            {
                "get_active_flop_weights",
                "get_builtin_flop_weights",
                "get_default_consensus_flop_weights",
                "set_active_flop_weights",
            },
        ),
        (
            "counted_float.benchmarking",
            {"FlopsBenchmarkResults", "run_counted_float_benchmark", "run_flops_benchmark"},
        ),
        (
            "counted_float.evaluation",
            {"CountingOverheadResults", "ExcludedFlopType", "PerFlopTypeOverhead", "evaluate_counting_overhead"},
        ),
    ],
)
def test_a_public_module_exports_exactly_these_names(module_name: str, exported_names: set[str]) -> None:
    # --- act --------------------------
    module = importlib.import_module(module_name)

    # --- assert -----------------------
    assert set(module.__all__) == exported_names
