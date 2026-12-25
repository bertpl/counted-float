import random

from counted_float._core.benchmarking.flops import ArrayGenerator, FlopsMicroBenchmark
from counted_float._core.micro_benchmarking import ContiguousBenchmarkRunner
from counted_float._core.models import MicroBenchmarkResult, SingleRunResult


def test_flops_micro_benchmark():
    # --- arrange ----------------------
    import numpy as np

    def test_function(n_executions: int, size: int, in_f: np.ndarray, out_f: np.ndarray, out_i: np.ndarray):
        for _ in range(n_executions):
            for i in range(size):
                out_f[i] = 2 * in_f[i]

    benchmark = FlopsMicroBenchmark(
        name="test", f=test_function, size=1234, array_init=ArrayGenerator.lin_range(0.9, 1.1)
    )

    # --- act --------------------------
    single_run_result = benchmark.run_once(n_executions=10)
    multi_run_result = ContiguousBenchmarkRunner(
        benchmark, n_runs_total=10, n_runs_warmup=2, n_seconds_per_run_target=0.01
    ).run()

    # --- assert -----------------------
    assert isinstance(single_run_result, SingleRunResult)
    assert isinstance(multi_run_result, MicroBenchmarkResult)


def test_flops_micro_benchmark_passes_the_execution_count_to_the_probe():
    """`run_once` and `run_slice` each call the benchmark's function `f` once, and pass it `n_executions`."""
    # --- arrange ----------------------
    probe_calls = []

    def recording_probe(n_executions: int, size: int, *arrays: object) -> None:
        """Record the execution count and the array size of each call."""
        probe_calls.append((n_executions, size))

    benchmark = FlopsMicroBenchmark(
        name="test", f=recording_probe, size=16, array_init=ArrayGenerator.lin_range(0.9, 1.1)
    )
    benchmark.prepare_suite(random.Random(0))

    # --- act --------------------------
    benchmark.run_once(n_executions=3)
    benchmark.run_slice(n_executions=5, round_index=0, cpu_freq_mhz=None)

    # --- assert -----------------------
    assert probe_calls == [(3, 16), (5, 16)]
