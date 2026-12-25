"""This module defines the base class of everything that a benchmark runner can time."""

import random
from abc import ABC, abstractmethod

from counted_float._core.models import SingleRunResult
from counted_float._core.utils import Timer, convert_nsecs_to_cycles


# ==================================================================================================
#  MicroBenchmark
# ==================================================================================================
class MicroBenchmark(ABC):
    """A micro-benchmark defines what is timed; a runner defines how often and when.

    A subclass implements `_run_benchmark`, the code to time. It overrides a preparation hook only when it
    has something to prepare; the time spent in the hooks is not part of a result.

    Each runner calls a different method of this class for 1 prepared, timed run:

    - `ContiguousBenchmarkRunner` calls `run_once`, which prepares with `_prepare_benchmark`.
    - `InterleavedBenchmarkRunner` calls `prepare_suite` once, and then `run_slice` for each slice. A slice is
      a short run between the runs of other benchmarks, and `run_slice` prepares it with `prepare_slice`.
    """

    def __init__(self, name: str, single_execution: str = "execution") -> None:
        """Create a micro-benchmark.

        Args:
            name: Name of the benchmark, for printing.
            single_execution: A text that says what 1 execution is, such as "1000 iterations".
        """
        self.name = name
        self.single_execution = single_execution

    # --------------------------------------------------------------------------
    #  Timed runs
    # --------------------------------------------------------------------------
    def run_once(self, n_executions: int) -> SingleRunResult:
        """Call `_prepare_benchmark`, then time 1 call of `_run_benchmark` with `n_executions` executions.

        The result holds the elapsed time only, no clock cycles.
        """
        self._prepare_benchmark(n_executions)
        with Timer() as t:
            self._run_benchmark(n_executions)
        return SingleRunResult(
            n_executions=n_executions,
            t_nsecs=t.t_elapsed_nsec(),
            t_cycles=None,
        )

    def run_slice(self, n_executions: int, round_index: int, cpu_freq_mhz: float | None) -> SingleRunResult:
        """Call `prepare_slice`, then time 1 call of `_run_benchmark` with `n_executions` executions.

        `round_index` counts the runner's rounds and restarts at 0 in each phase; `prepare_slice` can use
        it to vary the input between rounds. When `cpu_freq_mhz` is None, the result holds no clock cycles.
        """
        self.prepare_slice(n_executions, round_index)
        with Timer() as t:
            self._run_benchmark(n_executions)
        return SingleRunResult(
            n_executions=n_executions,
            t_nsecs=t.t_elapsed_nsec(),
            t_cycles=None
            if cpu_freq_mhz is None
            else convert_nsecs_to_cycles(nsec=t.t_elapsed_nsec(), cpu_freq_mhz=cpu_freq_mhz),
        )

    # --------------------------------------------------------------------------
    #  Hooks
    # --------------------------------------------------------------------------
    def prepare_suite(self, rng: random.Random) -> None:  # noqa: B027 -- optional hook, deliberately non-abstract
        """Prepare the benchmark once, before the first slice of an interleaved run.

        The default does nothing. A subclass can create its arrays here.

        Args:
            rng: The random generator for input values, which makes them reproducible when the runner has a
                seed.
        """

    def prepare_slice(self, n_executions: int, round_index: int) -> None:
        """Prepare 1 slice of an interleaved run.

        The default calls `_prepare_benchmark`. A subclass that creates its arrays in `prepare_suite`
        overrides this with something faster, such as selecting 1 of these arrays, so that little time passes
        between the slices.

        Args:
            n_executions: Number of executions in the slice.
            round_index: Number of the round, which restarts at 0 in each phase. A subclass can use it to vary
                the input between rounds.
        """
        self._prepare_benchmark(n_executions)

    def _prepare_benchmark(self, n_executions: int) -> None:  # noqa: B027 -- optional hook, deliberately non-abstract
        """Prepare a run of `n_executions` executions.

        The default does nothing. A subclass that needs new data for each run overrides it.
        """

    @abstractmethod
    def _run_benchmark(self, n_executions: int) -> None:
        """Run the timed code `n_executions` times. All time spent in this method is measured."""
        ...
