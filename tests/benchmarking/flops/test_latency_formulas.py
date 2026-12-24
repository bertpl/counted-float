"""This test pins the formulas that turn the timings of the benchmark probes into a latency per flop type."""

import pytest

from counted_float._core.benchmarking.flops import FlopsBenchmarkSuite
from counted_float._core.micro_benchmarking import InterleavedBenchmarkRunner
from counted_float._core.models import FlopsBenchmarkType, FlopType, MicroBenchmarkResult, SingleRunResult
from counted_float.benchmarking import run_flops_benchmark

ARRAY_SIZE = 1000  # this is the array size by which the benchmark suite divides a probe's cycle count

# Each probe gets a longer timing than the previous one, so that a formula with a wrong probe gives a
# different latency. The growth keeps every latency above the benchmark suite's minimum, which is a
# fraction of the ADD latency.
CYCLES_PER_ELEMENT = {benchmark_type: 1.12**i for i, benchmark_type in enumerate(FlopsBenchmarkType)}

# The latencies in cycles that follow from those timings, in the order of the JSON output. F2I and I2F
# are missing because no probe measures them.
EXPECTED_LATENCIES = {
    FlopType.ABS: 0.284928,
    FlopType.MINUS: 0.1344,
    FlopType.COPYSIGN: 0.45351936,
    FlopType.COMP: 454.6836902,
    FlopType.RND: 1.090681407,
    FlopType.ADD: 0.6423416832,
    FlopType.SUB: 0.8538226852,
    FlopType.MUL: 34.68026278,
    FlopType.DIV: 43.50292163,
    FlopType.FMA: 54.57006489,
    FlopType.SQRT: 1.355963176,
    FlopType.CBRT: 1.653078757,
    FlopType.EXP: 0.372701785,
    FlopType.EXP2: 0.4675171191,
    FlopType.EXP10: 0.5864534742,
    FlopType.LOG: 1.985848208,
    FlopType.LOG2: 2.775975993,
    FlopType.LOG10: 3.767112285,
    FlopType.POW: 22.03993396,
    FlopType.SIN: 5.01039365,
    FlopType.COS: 5.746040888,
    FlopType.TAN: 6.569965795,
    FlopType.ASIN: 2.48236804,
    FlopType.ACOS: 3.515899443,
    FlopType.ATAN: 9.683848264,
    FlopType.ATAN2: 10.98031006,
    FlopType.HYPOT: 12.43234726,
    FlopType.HYPOT_XARG: 0.3035725787,
    FlopType.DIST: 17.92007214,
    FlopType.DIST_XARG: 0.3808014427,
    FlopType.SUMPROD: 22.76386649,
    FlopType.SUMPROD_XELEM: 0.4776773297,
    FlopType.LOG1P: 28.83992212,
    FlopType.EXPM1: 3.595190655,
    FlopType.FMOD: 36.46172631,
    FlopType.REMAINDER: 40.97153347,
    FlopType.TANH: 46.02251748,
    FlopType.ASINH: 51.67961958,
    FlopType.SINH: 6.335954349,
    FlopType.ACOSH: 65.1118428,
    FlopType.COSH: 7.947821136,
    FlopType.ATANH: 9.969746833,
    FlopType.GAMMA: 12.50605043,
    FlopType.LGAMMA: 26.51282691,
    FlopType.ERF: 145.2975035,
    FlopType.ERFC: 162.8676039,
}


def _build_fixed_timing_results(runner: InterleavedBenchmarkRunner) -> dict[FlopsBenchmarkType, MicroBenchmarkResult]:
    """Return 1 run per benchmark, each with its fixed timing."""
    return {
        benchmark_type: MicroBenchmarkResult(
            warmup_runs=[],
            benchmark_runs=[
                SingleRunResult(n_executions=1, t_nsecs=1.0, t_cycles=ARRAY_SIZE * CYCLES_PER_ELEMENT[benchmark_type])
            ],
        )
        for benchmark_type in runner.benchmarks
    }


def test_each_latency_is_computed_from_the_right_probes(monkeypatch: pytest.MonkeyPatch) -> None:
    # --- arrange ----------------------
    monkeypatch.setattr(InterleavedBenchmarkRunner, "run", _build_fixed_timing_results)

    # --- act --------------------------
    latencies = run_flops_benchmark(verbose=False).estimated_flop_latencies

    # --- assert -----------------------
    assert list(latencies) == list(EXPECTED_LATENCIES)
    assert latencies == pytest.approx(EXPECTED_LATENCIES, rel=1e-8)


def test_every_expected_latency_lies_above_the_minimum() -> None:
    """Every expected latency lies above the benchmark suite's minimum, which would hide a wrong formula."""
    assert (
        min(EXPECTED_LATENCIES.values())
        > FlopsBenchmarkSuite.MIN_LATENCY_ADD_FRACTION * EXPECTED_LATENCIES[FlopType.ADD]
    )
