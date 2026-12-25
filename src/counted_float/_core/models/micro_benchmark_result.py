from __future__ import annotations

from counted_float._core.utils import quantile

from .base import JsonReprModel


class SingleRunResult(JsonReprModel):
    """Result of a single run of our micro-benchmark_runs for a give # of executions."""

    n_executions: int
    t_nsecs: float  # total elapsed time in nanoseconds
    # total elapsed time in cpu cycles, or None when the caller supplied no CPU frequency —
    # timing is what this records, and cycles are a view only a caller that knows the clock can ask for
    t_cycles: float | None

    def nsecs_per_exec(self) -> float:
        return self.t_nsecs / self.n_executions

    def cycles_per_exec(self) -> float | None:
        return None if self.t_cycles is None else self.t_cycles / self.n_executions


class Quantiles(JsonReprModel):
    """Class to represent a fixed set of quantiles of an (empirical) distribution.

    q10 is optional for backward compatibility: results collected before interleaved
    execution (which uses q10 as its latency estimator) only carry q25/q50/q75.
    """

    q10: float | None = None
    q25: float
    q50: float
    q75: float

    def format_uncertainty_suffix(self) -> str:
        """' ± X.X%' to append after the median, or '' when the median is zero.

        The uncertainty is half the inter-quartile range as a percentage of the median. A zero
        median arises when most runs measure zero elapsed time (e.g. a dead-code-eliminated probe
        on a coarse-resolution clock); no percentage of it is meaningful, so the suffix — separator
        included, which is why the method owns the '±' — is omitted entirely.
        """
        if self.q50 == 0:
            return ""
        else:
            return f" ± {50 * (self.q75 - self.q25) / self.q50:4.1f}%"


class MicroBenchmarkResult(JsonReprModel):
    """Results of all runs in the micro-benchmark_runs (warmup_runs + actual benchmark_runs runs)."""

    warmup_runs: list[SingleRunResult]
    benchmark_runs: list[SingleRunResult]

    def get_nsecs_per_exec_quantile(self, q: float) -> float:
        """Returns a specific quantile of all results in the 'benchmark_runs' category expressed as nsecs/execution."""
        return quantile([el.nsecs_per_exec() for el in self.benchmark_runs], q)

    def get_cycles_per_exec_quantile(self, q: float) -> float:
        """Returns a specific quantile of all results in the 'benchmark_runs' category expressed as cycles/execution.

        Only meaningful when every run carries a CPU frequency; asking otherwise is a caller error
        rather than a reason to invent a nominal clock.
        """
        per_exec = [el.cycles_per_exec() for el in self.benchmark_runs]
        if any(value is None for value in per_exec):
            raise ValueError("these runs were measured without a CPU frequency, so they have no cycle counts")
        return quantile([value for value in per_exec if value is not None], q)

    def summary_stats_nsecs_per_exec(self) -> Quantiles:
        """Return quantiles of the time per execution, in nanoseconds, over the benchmark runs without the warmup.

        Outliers affect quantiles less than a mean and a standard deviation.
        """
        return Quantiles(
            q10=self.get_nsecs_per_exec_quantile(q=0.10),
            q25=self.get_nsecs_per_exec_quantile(q=0.25),
            q50=self.get_nsecs_per_exec_quantile(q=0.50),
            q75=self.get_nsecs_per_exec_quantile(q=0.75),
        )

    def has_cycle_counts(self) -> bool:
        """Whether these runs were measured against a known CPU frequency."""
        return all(el.t_cycles is not None for el in self.benchmark_runs)

    def summary_stats_cycles_per_exec(self) -> Quantiles:
        # summary statistics of cycles_per_exec
        return Quantiles(
            q10=self.get_cycles_per_exec_quantile(q=0.10),
            q25=self.get_cycles_per_exec_quantile(q=0.25),
            q50=self.get_cycles_per_exec_quantile(q=0.50),
            q75=self.get_cycles_per_exec_quantile(q=0.75),
        )
