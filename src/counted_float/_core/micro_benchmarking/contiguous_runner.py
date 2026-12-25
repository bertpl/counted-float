"""Run a single micro-benchmark contiguously.

All runs of the benchmark follow each other directly, and the number of executions per run is
adapted until a run takes a target time.

Use `InterleavedBenchmarkRunner` for results that will be subtracted from each other: when several
benchmarks run contiguously, one after the other, a disturbance of the machine can slow down one and
not the next.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from counted_float._core.models import MicroBenchmarkResult
from counted_float._core.utils import Timer, format_time_duration

from .output import console

if TYPE_CHECKING:
    from counted_float._core.models import SingleRunResult

    from .micro_benchmark import MicroBenchmark


class ContiguousBenchmarkRunner:
    """A contiguous runner runs 1 MicroBenchmark many times in a row.

    Each run repeats the benchmark `n_executions` times, a number that is adapted to a target time
    per run. The first runs are warmup: they let this number settle, and bring the processor and its
    caches into a stable state. The timing statistics leave the warmup runs out.

    Python's own `timeit` is similar, but has no warmup. The statistics here are a median and a
    quantile-based range, which outliers affect less than a mean and a standard deviation.
    """

    MAX_N_EXECUTIONS_FACTOR = 10  # never adjust n_executions by more than this factor (up or down)
    MAX_N_EXECUTIONS = 10**12  # absolute cap; unbounded growth (e.g. when a jit-compiled probe is
    #                            dead-code-eliminated and runtime stays flat) would overflow int64

    def __init__(
        self,
        benchmark: MicroBenchmark,
        *,
        n_runs_total: int = 20,
        n_runs_warmup: int = 5,
        n_seconds_per_run_target: float = 0.5,
    ) -> None:
        """Create a runner for 1 benchmark.

        Args:
            benchmark: The benchmark to run. The printed progress shows its name and its unit of execution.
            n_runs_total: Total number of runs, warmup included.
            n_runs_warmup: How many of these runs, counted from the first, are warmup.
            n_seconds_per_run_target: Target wall time per run, preparation included.
        """
        self.benchmark = benchmark
        self.n_runs_total = n_runs_total
        self.n_runs_warmup = n_runs_warmup
        self.n_seconds_per_run_target = n_seconds_per_run_target

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def run(self) -> MicroBenchmarkResult:
        """Run the benchmark `n_runs_total` times and return the timing of every run.

        The first run makes 1 execution. After each run, `n_executions` is rescaled so that the next run
        should take the target time. Progress is printed to the shared benchmark console, which
        `output_quiet` silences.
        """
        console.print(f"{self.benchmark.name.ljust(35)}: ", end="")

        n_executions = 1
        warmup_runs: list[SingleRunResult] = []
        benchmark_runs: list[SingleRunResult] = []
        for i in range(self.n_runs_total):
            # --- run ----------------------------
            with Timer() as t:
                single_run_result = self.benchmark.run_once(n_executions)

            # --- capture result -----------------
            if i < self.n_runs_warmup:
                console.print("w", end="")
                warmup_runs.append(single_run_result)
            else:
                console.print(".", end="")
                benchmark_runs.append(single_run_result)

            # --- adjust n_executions ------------
            n_executions = self._compute_next_n_executions(n_executions, t_run_sec=t.t_elapsed_sec())

        # --- report + return --------------------
        result = MicroBenchmarkResult(warmup_runs=warmup_runs, benchmark_runs=benchmark_runs)
        stats_nsecs = result.summary_stats_nsecs_per_exec()
        s_time_duration = f"{format_time_duration(stats_nsecs.q50)}{stats_nsecs.format_uncertainty_suffix()}"
        console.print(f"   [{s_time_duration} ]  /  {self.benchmark.single_execution}")
        return result

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    def _compute_next_n_executions(self, n_executions: int, t_run_sec: float) -> int:
        """Return the `n_executions` for the next run, after a run that took `t_run_sec` in total."""
        # an immeasurably fast run counts as 1 ns, so that the division below is always possible
        t_run_sec = max(t_run_sec, 1e-9)
        n_executions_min = max(1, int(n_executions / self.MAX_N_EXECUTIONS_FACTOR))
        n_executions_max = min(int(n_executions * self.MAX_N_EXECUTIONS_FACTOR), self.MAX_N_EXECUTIONS)
        n_executions_for_target_time = int(n_executions * self.n_seconds_per_run_target / t_run_sec)
        return max(n_executions_min, min(n_executions_max, n_executions_for_target_time))
