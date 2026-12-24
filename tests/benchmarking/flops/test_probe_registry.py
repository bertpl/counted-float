import subprocess
import sys

from counted_float._core.benchmarking.flops.array_generator import ArrayGeneratorLinear, ArrayGeneratorLog
from counted_float._core.benchmarking.flops.probe_registry import flops_probe_specs
from counted_float._core.models import FlopsBenchmarkType

FBT = FlopsBenchmarkType

# The timing of a probe can depend on the range of its input values, so latencies that were measured with different
# ranges can't be compared. These literal values make a changed range fail a test.
BENCHMARK_TYPES_BY_INPUT_RANGE = {
    (ArrayGeneratorLinear, 1.0, 2.0): (FBT.BASELINE,),
    (ArrayGeneratorLinear, -1e16, 1e16): (
        FBT.ADD,
        FBT.ADD_MINUS,
        FBT.ADD_ABS,
        FBT.ADD_COPYSIGN,
        FBT.ADD_ADD,
        FBT.ADD_SUB,
        FBT.ADD_ROUND,
        FBT.ADD_CBRT,
        FBT.SUB,
        FBT.SUB_SUB,
    ),
    (ArrayGeneratorLinear, 0.0, 1e16): (FBT.ADD_SQRT,),
    (ArrayGeneratorLinear, 1e10, 1e100): (
        FBT.ADD_LOG,
        FBT.ADD_LOG_EXP,
        FBT.ADD_LOG2,
        FBT.ADD_LOG2_EXP2,
        FBT.ADD_LOG10,
        FBT.ADD_LOG10_EXP10,
        FBT.ADD_LOG1P,
        FBT.ADD_LOG1P_EXPM1,
    ),
    (ArrayGeneratorLinear, -100.0, 100.0): (
        FBT.ADD_SIN,
        FBT.ADD_COS,
        FBT.ADD_TAN,
        FBT.ADD_SIN_ASIN,
        FBT.ADD_SIN_ACOS,
        FBT.ADD_ATAN,
        FBT.ADD_ATAN2,
    ),
    (ArrayGeneratorLinear, -1e6, 1e6): (
        FBT.ADD_HYPOT,
        FBT.ADD_HYPOT_SCALED2,
        FBT.ADD_HYPOT_SCALED8,
        FBT.ADD_DIST2,
        FBT.ADD_DIST8,
        FBT.ADD_HALFSIN,
        FBT.ADD_HALFSIN_ATANH,
        FBT.ADD_GAMMABASE,
        FBT.ADD_GAMMABASE_GAMMA,
        FBT.ADD_GAMMABASE_LGAMMA,
    ),
    (ArrayGeneratorLinear, -1.0, 1.0): (FBT.ADD_SUMPROD2, FBT.ADD_SUMPROD8),
    (ArrayGeneratorLog, 1e-16, 1e16): (
        FBT.ADD_FMOD,
        FBT.ADD_REMAINDER,
        FBT.MUL,
        FBT.MUL_MUL,
        FBT.DIV,
        FBT.DIV_DIV,
        FBT.FMA,
        FBT.FMA_FMA,
    ),
    (ArrayGeneratorLinear, -5.0, 5.0): (FBT.ADD_TANH,),
    (ArrayGeneratorLinear, 0.5, 3.0): (FBT.ADD_ASINH, FBT.ADD_ASINH_SINH),
    (ArrayGeneratorLinear, 2.0, 10.0): (FBT.ADD_ACOSH, FBT.ADD_ACOSH_COSH),
    (ArrayGeneratorLinear, 0.5, 2.0): (FBT.ADD_ERF,),
    (ArrayGeneratorLinear, 0.5, 2.5): (FBT.ADD_ERFC,),
    (ArrayGeneratorLog, 0.1, 10.0): (FBT.POW, FBT.POW_POW),
    (ArrayGeneratorLinear, 1.0, 1e16): (FBT.LTE_ADDSUB,),
}


def test_the_registry_has_every_probe_in_the_order_of_the_enum():
    # --- act --------------------------
    specs = flops_probe_specs()

    # --- assert -----------------------
    assert [spec.benchmark_type for spec in specs] == list(FlopsBenchmarkType)


def test_each_spec_holds_the_probe_function_of_its_benchmark_type():
    # --- act --------------------------
    function_names = {spec.benchmark_type: spec.probe.__name__ for spec in flops_probe_specs()}

    # --- assert -----------------------
    assert function_names == {benchmark_type: f"f_{benchmark_type}" for benchmark_type in FlopsBenchmarkType}


def test_each_probe_has_its_input_range():
    # --- act --------------------------
    input_ranges = {
        spec.benchmark_type: (type(spec.inputs), spec.inputs.min_value, spec.inputs.max_value)
        for spec in flops_probe_specs()
    }

    # --- assert -----------------------
    assert input_ranges == {
        benchmark_type: input_range
        for input_range, benchmark_types in BENCHMARK_TYPES_BY_INPUT_RANGE.items()
        for benchmark_type in benchmark_types
    }


def test_importing_the_flops_package_loads_no_probes():
    """Importing the package works without a C math library, which the probes need when they are imported."""
    # --- arrange ----------------------
    script = """
import sys
import counted_float._core.benchmarking.flops
import counted_float._core.benchmarking.flops.probe_registry

print({"numba", "counted_float._core.benchmarking.flops.flops_probes"} & set(sys.modules))
"""

    # --- act --------------------------
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)  # noqa: S603

    # --- assert -----------------------
    assert result.stdout.strip() == "set()"
