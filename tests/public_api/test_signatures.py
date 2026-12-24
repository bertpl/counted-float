"""These tests pin how each public function, constructor and method is called.

Signatures are compared without annotations, because the text of an annotation differs between Python
versions. The type hints are only checked to resolve, so that tools which read them keep working.
"""

import inspect
import sys
from collections.abc import Callable
from typing import get_type_hints

import pytest

import counted_float
from counted_float import FlopCounts, FlopType, benchmarking, config, evaluation

SIGNATURES = {
    counted_float: {
        "BuiltInData.benchmarks": "()",
        "BuiltInData.get_flop_weights": "(key_filter='')",
        "BuiltInData.get_flop_weights_dict": "(key_filter='')",
        "BuiltInData.show": "(key_filter='')",
        "CountedFloat": "(value)",
        "CountedFloat.as_integer_ratio": "(self)",
        "CountedFloat.conjugate": "(self)",
        "CountedFloat.is_integer": "(self)",
        "FlopCountingContext": "(verbosity=<Verbosity.OFF: 'off'>)",
        "FlopCountingContext.flop_counts": "(self)",
        "FlopCountingContext.is_active": "(self)",
        "FlopCountingContext.pause": "(self)",
        "FlopCountingContext.resume": "(self)",
        "FlopCounts.as_dict": "(self, nonzero_only=False)",
        "FlopCounts.copy": "(self)",
        "FlopCounts.field_names": "()",
        "FlopCounts.reset": "(self)",
        "FlopCounts.show": "(self, weights=None)",
        "FlopCounts.total_count": "(self)",
        "FlopCounts.total_weighted_cost": "(self, weights=None)",
        "FlopType.from_serialized_key": "(key)",
        "FlopType.long_name": "(self)",
        "FlopWeights": "(*, weights)",
        "FlopWeights.as_geo_mean": "(all_flop_weights, fill_missing_data=True)",
        "FlopWeights.from_abs_flop_costs": "(flop_costs)",
        "FlopWeights.get_sorted_flop_types": "(self)",
        "FlopWeights.has_missing_data": "(self)",
        "FlopWeights.round": "(self, mode='10%')",
        "FlopWeights.show": "(self)",
        "PauseFlopCounting": "()",
        "Quantiles": "(*, q10=None, q25, q50, q75)",
        "Quantiles.format_uncertainty_suffix": "(self)",
        "Quantiles.show": "(self)",
        "SystemInfo.from_system": "()",
        "SystemInfo.show": "(self)",
        "UncountedOperationError": "(operation, consequence, location)",
    },
    config: {
        "get_active_flop_weights": "()",
        "get_builtin_flop_weights": "(key_filter='', rounding_mode='10%')",
        "get_default_consensus_flop_weights": "(rounding_mode='10%')",
        "set_active_flop_weights": "(weights)",
    },
    benchmarking: {
        "FlopsBenchmarkResults": "(*, system, benchmark_settings, n_cycles_per_op, estimated_flop_latencies)",
        "FlopsBenchmarkResults.flop_weights": "(self)",
        "FlopsBenchmarkResults.show": "(self)",
        "run_flops_benchmark": (
            "(t_slice_target_ms=20.0, n_rounds_measure=200, n_rounds_warmup=3, seed=None, verbose=True)"
        ),
    },
    evaluation: {
        "CountingOverheadResults": (
            "(*, per_flop_type, excluded_flop_types, practical_workload_label, float_time_nsec,"
            " counted_float_time_nsec)"
        ),
        "CountingOverheadResults.geomean_overhead_ratio": "(self)",
        "CountingOverheadResults.practical_overhead_ratio": "(self)",
        "CountingOverheadResults.show": "(self)",
        "ExcludedFlopType": "(*, flop_type, reason)",
        "ExcludedFlopType.show": "(self)",
        "PerFlopTypeOverhead": "(*, flop_type, expression, float_time_nsec, counted_float_time_nsec)",
        "PerFlopTypeOverhead.overhead_ratio": "(self)",
        "PerFlopTypeOverhead.show": "(self)",
        "evaluate_counting_overhead": "(t_target_sec=0.1, verbose=True)",
    },
}
if sys.version_info >= (3, 14):  # float.from_number is new there
    SIGNATURES[counted_float]["CountedFloat.from_number"] = "(number)"

# the hints of these methods name types that are imported for type checkers only
_HINTS_THAT_DO_NOT_RESOLVE = {"FlopCounts.show", "FlopCounts.total_weighted_cost", "FlopWeights.as_geo_mean"}


def _resolve(module: object, path: str) -> Callable:
    """Return the callable at a dotted path inside a module."""
    target = module
    for name in path.split("."):
        target = getattr(target, name)
    return target


def _signature_without_annotations(function: Callable) -> str:
    """Return the signature as text, with parameter names, kinds, order and defaults only."""
    signature = inspect.signature(function)
    parameters = [parameter.replace(annotation=parameter.empty) for parameter in signature.parameters.values()]
    return str(signature.replace(parameters=parameters, return_annotation=signature.empty))


@pytest.mark.parametrize(
    ("module", "path", "expected"),
    [
        pytest.param(module, path, expected, id=f"{module.__name__}.{path}")
        for module, signatures in SIGNATURES.items()
        for path, expected in signatures.items()
    ],
)
def test_a_public_callable_keeps_its_parameters(module: object, path: str, expected: str) -> None:
    assert _signature_without_annotations(_resolve(module, path)) == expected


def test_flop_counts_takes_1_count_per_flop_type_in_enum_order() -> None:
    # --- arrange ----------------------
    expected = ", ".join(f"{flop_type.name}=0" for flop_type in FlopType)

    # --- act / assert -----------------
    assert _signature_without_annotations(FlopCounts) == f"({expected})"


@pytest.mark.parametrize(
    ("module", "path"),
    [
        pytest.param(module, path, id=f"{module.__name__}.{path}")
        for module, signatures in SIGNATURES.items()
        for path in signatures
        if path not in _HINTS_THAT_DO_NOT_RESOLVE
    ],
)
def test_the_type_hints_of_a_public_callable_resolve(module: object, path: str) -> None:
    # --- arrange ----------------------
    target = _resolve(module, path)
    if isinstance(target, type):
        target = target.__init__

    # --- act / assert -----------------
    get_type_hints(target)  # raises NameError for a hint that names an unknown type
