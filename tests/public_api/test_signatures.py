"""These tests pin how each public function, constructor and method is called.

Signatures are compared without annotations, because the text of an annotation differs between Python
versions. Of the type hints, the tests check only that `typing.get_type_hints` can resolve them,
so that tools that read them keep working.
"""

import enum
import inspect
import sys
from collections.abc import Callable, Iterator
from operator import attrgetter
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
_CALLABLES_WITH_UNRESOLVABLE_HINTS = {"FlopCounts.show", "FlopCounts.total_weighted_cost", "FlopWeights.as_geo_mean"}


# These callables have no entry in `SIGNATURES`:
#   - `FlopCounts` has its own test below.
#   - `FlopType` and `Verbosity` are enums.
#   - `BuiltInData` has no constructor of its own.
#   - `SystemInfo` has an empty signature, although its fields are required.
#   - `run_counted_float_benchmark` is a deprecated alias.
#   - The methods are called only by the package itself or by pydantic.
_CALLABLES_NOT_IN_SIGNATURES = {
    "BuiltInData",
    "FlopCounts",
    "FlopCounts.note",
    "FlopType",
    "FlopWeights.ensure_all_flop_types_present",
    "FlopWeights.normalize_keys_and_missing_weights",
    "FlopWeights.serialize_weights",
    "FlopsBenchmarkResults.normalize_latency_keys",
    "FlopsBenchmarkResults.serialize_latencies",
    "SystemInfo",
    "Verbosity",
    "run_counted_float_benchmark",
}


def _public_callable_paths(module: object) -> Iterator[str]:
    """Yield the path of each exported callable of a module, and of the methods that an exported class defines."""
    for name in module.__all__:
        if name == "run_counted_float_benchmark":  # reading the deprecated alias would warn
            yield name
            continue
        exported = getattr(module, name)
        if callable(exported):
            yield name
        if isinstance(exported, type):
            for attribute in vars(exported):
                value = getattr(exported, attribute)
                if not attribute.startswith("_") and callable(value) and not isinstance(value, enum.Enum):
                    yield f"{name}.{attribute}"


def _signature_without_annotations(function: Callable) -> str:
    """Return the signature as text, with parameter names, kinds, order and defaults only."""
    signature = inspect.signature(function)
    parameters = [parameter.replace(annotation=parameter.empty) for parameter in signature.parameters.values()]
    return str(signature.replace(parameters=parameters, return_annotation=signature.empty))


@pytest.mark.parametrize(
    ("module", "path", "expected_signature"),
    [
        pytest.param(module, path, expected_signature, id=f"{module.__name__}.{path}")
        for module, signatures in SIGNATURES.items()
        for path, expected_signature in signatures.items()
    ],
)
def test_a_public_callable_keeps_its_parameters(module: object, path: str, expected_signature: str) -> None:
    assert _signature_without_annotations(attrgetter(path)(module)) == expected_signature


@pytest.mark.parametrize("module", SIGNATURES, ids=lambda module: module.__name__)
def test_every_public_callable_has_a_pinned_signature(module: object) -> None:
    # --- act --------------------------
    unpinned = set(_public_callable_paths(module)) - set(SIGNATURES[module]) - _CALLABLES_NOT_IN_SIGNATURES

    # --- assert -----------------------
    assert unpinned == set()


def test_flop_counts_takes_1_count_per_flop_type_in_enum_order() -> None:
    # --- arrange ----------------------
    expected_parameters = ", ".join(f"{flop_type.name}=0" for flop_type in FlopType)

    # --- act / assert -----------------
    assert _signature_without_annotations(FlopCounts) == f"({expected_parameters})"


@pytest.mark.parametrize(
    ("module", "path"),
    [
        pytest.param(module, path, id=f"{module.__name__}.{path}")
        for module, signatures in SIGNATURES.items()
        for path in signatures
        if path not in _CALLABLES_WITH_UNRESOLVABLE_HINTS
    ],
)
def test_the_type_hints_of_a_public_callable_resolve(module: object, path: str) -> None:
    # --- arrange ----------------------
    target = attrgetter(path)(module)
    if isinstance(target, type):
        target = target.__init__

    # --- act / assert -----------------
    get_type_hints(target)  # a hint that names an unknown type raises NameError
