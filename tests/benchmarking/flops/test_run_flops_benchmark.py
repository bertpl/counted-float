import pytest

from counted_float._core.benchmarking import run_flops_benchmark
from counted_float._core.benchmarking.flops import flops_benchmark_suite
from counted_float._core.micro_benchmarking import InterleavedBenchmarkRunner
from counted_float._core.models import MicroBenchmarkResult, SingleRunResult


def test_run_flops_benchmark():
    # simple test to see if no exceptions are raised
    result = run_flops_benchmark(t_slice_target_ms=0.1, n_rounds_measure=5, n_rounds_warmup=1, seed=42)
    result.show()


def test_run_flops_benchmark_verbose_false_is_silent(capsys):
    # --- act --------------------------
    run_flops_benchmark(t_slice_target_ms=0.1, n_rounds_measure=5, n_rounds_warmup=1, seed=42, verbose=False)

    # --- assert -----------------------
    assert capsys.readouterr().out == ""


def test_run_flops_benchmark_warns_when_cpu_freq_unavailable(monkeypatch):
    """A missing CPU-frequency reading is surfaced as a RuntimeWarning, even with progress silenced."""

    # --- arrange ----------------------
    monkeypatch.setattr(flops_benchmark_suite, "get_cpu_frequency_mhz_current", lambda: None)

    # --- act / assert -----------------
    with pytest.warns(RuntimeWarning, match="frequency is unavailable"):
        run_flops_benchmark(t_slice_target_ms=0.1, n_rounds_measure=5, n_rounds_warmup=1, seed=42, verbose=False)


def test_run_flops_benchmark_no_freq_warning_when_available(monkeypatch, recwarn):
    """When the CPU frequency reads back, no nanoseconds/frequency warning is emitted."""

    # --- arrange ----------------------
    monkeypatch.setattr(flops_benchmark_suite, "get_cpu_frequency_mhz_current", lambda: 3000.0)

    # --- act --------------------------
    run_flops_benchmark(t_slice_target_ms=0.1, n_rounds_measure=5, n_rounds_warmup=1, seed=42, verbose=False)

    # --- assert -----------------------
    assert not [w for w in recwarn if issubclass(w.category, RuntimeWarning) and "frequency" in str(w.message)]


def test_run_flops_benchmark_passes_every_setting_to_the_runner(monkeypatch):
    """The runner gets the 4 settings of the caller, each of which differs from its default here."""
    # --- arrange ----------------------
    settings = {"t_slice_target_ms": 0.5, "n_rounds_measure": 7, "n_rounds_warmup": 2, "seed": 42}
    runners = []

    def record_runner(runner):
        runners.append(runner)
        run = SingleRunResult(n_executions=1, t_nsecs=1.0, t_cycles=1.0)
        return {key: MicroBenchmarkResult(warmup_runs=[], benchmark_runs=[run]) for key in runner.benchmarks}

    monkeypatch.setattr(InterleavedBenchmarkRunner, "run", record_runner)

    # --- act --------------------------
    run_flops_benchmark(**settings, verbose=False)

    # --- assert -----------------------
    assert [{name: getattr(runner, name) for name in settings} for runner in runners] == [settings]
