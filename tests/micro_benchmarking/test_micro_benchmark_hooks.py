"""These tests check how `run_once` and `run_slice` of MicroBenchmark prepare and time 1 run."""

import time

import pytest

from counted_float._core.micro_benchmarking import MicroBenchmark


# ==================================================================================================
#  Helpers
# ==================================================================================================
class RecordingBenchmark(MicroBenchmark):
    """This benchmark records which method was called with which n_executions; each call takes 1 us on a fake clock."""

    def __init__(self, monkeypatch) -> None:
        super().__init__(name="recording")
        self.calls: list[tuple[str, int]] = []
        self._now_ns = 0
        monkeypatch.setattr(time, "perf_counter_ns", lambda: self._now_ns)

    def _prepare_benchmark(self, n_executions: int) -> None:
        self._now_ns += 1_000
        self.calls.append(("prepare", n_executions))

    def _run_benchmark(self, n_executions: int) -> None:
        self._now_ns += 1_000
        self.calls.append(("run", n_executions))


class NoPreparationBenchmark(MicroBenchmark):
    """This benchmark implements only the timed method."""

    def __init__(self) -> None:
        super().__init__(name="no-preparation")
        self.n_executions_per_run: list[int] = []

    def _run_benchmark(self, n_executions: int) -> None:
        self.n_executions_per_run.append(n_executions)


# ==================================================================================================
#  Tests
# ==================================================================================================
@pytest.mark.parametrize(
    ("method_name", "kwargs"),
    [
        ("run_once", {}),
        ("run_slice", {"round_index": 0, "cpu_freq_mhz": None}),
    ],
)
def test_a_run_prepares_first_and_times_only_the_benchmark(monkeypatch, method_name: str, kwargs: dict):
    """`run_once` and `run_slice` pass n_executions on, and leave the preparation out of the measured time."""
    # --- arrange ----------------------
    benchmark = RecordingBenchmark(monkeypatch)

    # --- act --------------------------
    result = getattr(benchmark, method_name)(n_executions=7, **kwargs)

    # --- assert -----------------------
    assert benchmark.calls == [("prepare", 7), ("run", 7)]
    assert result.n_executions == 7
    assert result.t_nsecs == 1_000
    assert result.t_cycles is None


def test_a_benchmark_without_preparation_runs_in_both_ways():
    """The preparation hooks are optional: a subclass needs only the timed method."""
    # --- arrange ----------------------
    benchmark = NoPreparationBenchmark()

    # --- act --------------------------
    benchmark.run_once(n_executions=3)
    benchmark.run_slice(n_executions=5, round_index=0, cpu_freq_mhz=None)

    # --- assert -----------------------
    assert benchmark.n_executions_per_run == [3, 5]
