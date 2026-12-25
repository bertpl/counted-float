"""This module defines the timings that a benchmark runner returns."""

from __future__ import annotations

from counted_float._core.utils import quantile

from .base import JsonReprModel


class SingleRunResult(JsonReprModel):
    """A `SingleRunResult` holds the time of 1 run, in which the benchmark was executed `n_executions` times.

    Attributes:
        n_executions: Number of executions in the run.
        t_nsecs: Time of the whole run, in nanoseconds.
        t_cycles: Time of the whole run, in clock cycles, or None if the caller gave no CPU frequency.
    """

    n_executions: int
    t_nsecs: float
    t_cycles: float | None

    def nsecs_per_exec(self) -> float:
        """Return the time per execution, in nanoseconds."""
        return self.t_nsecs / self.n_executions

    def cycles_per_exec(self) -> float | None:
        """Return the time per execution, in clock cycles, or None if the CPU frequency is not known."""
        return None if self.t_cycles is None else self.t_cycles / self.n_executions


class Quantiles(JsonReprModel):
    """A `Quantiles` object holds 4 quantiles of a set of measurements.

    `q10` is None in results from older versions, which did not run the benchmarks in turn.
    """

    q10: float | None = None
    q25: float
    q50: float
    q75: float

    def format_uncertainty_suffix(self) -> str:
        """Return a text such as " ±  1.2%" to print behind the median.

        The percentage is half the distance between `q25` and `q75`, relative to the median. For a median of
        0, the text is empty. That happens when most runs are too short for the clock.
        """
        if self.q50 == 0:
            return ""
        else:
            return f" ± {50 * (self.q75 - self.q25) / self.q50:4.1f}%"


class MicroBenchmarkResult(JsonReprModel):
    """A `MicroBenchmarkResult` holds the timings of all runs of 1 benchmark.

    The quantiles use only the benchmark runs, not the warmup runs before them.
    """

    warmup_runs: list[SingleRunResult]
    benchmark_runs: list[SingleRunResult]

    def get_nsecs_per_exec_quantile(self, q: float) -> float:
        """Return a quantile of the time per execution, in nanoseconds."""
        return quantile([el.nsecs_per_exec() for el in self.benchmark_runs], q)

    def get_cycles_per_exec_quantile(self, q: float) -> float:
        """Return a quantile of the time per execution, in clock cycles.

        Raises:
            ValueError: If the CPU frequency was not known for every run.
        """
        per_exec = [el.cycles_per_exec() for el in self.benchmark_runs]
        if any(value is None for value in per_exec):
            raise ValueError("these runs were measured without a CPU frequency, so they have no cycle counts")
        return quantile([value for value in per_exec if value is not None], q)

    def summary_stats_nsecs_per_exec(self) -> Quantiles:
        """Return the quantiles of the time per execution, in nanoseconds.

        Outliers affect quantiles less than a mean and a standard deviation.
        """
        return Quantiles(
            q10=self.get_nsecs_per_exec_quantile(q=0.10),
            q25=self.get_nsecs_per_exec_quantile(q=0.25),
            q50=self.get_nsecs_per_exec_quantile(q=0.50),
            q75=self.get_nsecs_per_exec_quantile(q=0.75),
        )

    def has_cycle_counts(self) -> bool:
        """Return whether the CPU frequency was known for every benchmark run."""
        return all(el.t_cycles is not None for el in self.benchmark_runs)

    def summary_stats_cycles_per_exec(self) -> Quantiles:
        """Return the quantiles of the time per execution, in clock cycles.

        Raises:
            ValueError: If the CPU frequency was not known for every run.
        """
        return Quantiles(
            q10=self.get_cycles_per_exec_quantile(q=0.10),
            q25=self.get_cycles_per_exec_quantile(q=0.25),
            q50=self.get_cycles_per_exec_quantile(q=0.50),
            q75=self.get_cycles_per_exec_quantile(q=0.75),
        )
