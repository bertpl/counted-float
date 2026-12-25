import random
from abc import ABC, abstractmethod

from counted_float._core.models import SingleRunResult
from counted_float._core.utils import Timer, convert_nsecs_to_cycles


# ==================================================================================================
#  Base class for micro-benchmarks
# ==================================================================================================
class MicroBenchmark(ABC):
    """A micro-benchmark defines what is timed; a runner defines how often and when.

    A child class implements `_run_benchmark`, the code to time. It overrides a preparation hook only
    when it has something to prepare; the time spent in the hooks is not part of a result.

    Each runner calls a different method of this class for 1 prepared, timed run:

      - `ContiguousBenchmarkRunner` calls `run_once`, which prepares with `_prepare_benchmark`
      - `InterleavedBenchmarkRunner` calls `prepare_suite` once, and then `run_slice` for each slice;
        a slice is a short run between the runs of other benchmarks, and `run_slice` prepares it with
        `prepare_slice`
    """

    def __init__(self, name: str, single_execution: str = "execution") -> None:
        self.name = name
        self.single_execution = single_execution

    # --------------------------------------------------------------------------
    #  Timed runs
    # --------------------------------------------------------------------------
    def run_once(self, n_executions: int) -> SingleRunResult:
        """Call `_prepare_benchmark`, then time 1 call of `_run_benchmark` with `n_executions` executions.

        The result holds the elapsed time only, no cpu cycles.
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
        it to vary the input between rounds. When `cpu_freq_mhz` is None, the result holds no cpu cycles.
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
        """One-time setup before interleaved execution (buffer allocation, input pools).

        Default: no-op — subclasses that pre-generate data override this; `rng` makes
        that generation reproducible when the caller passes a seeded instance.
        """

    def prepare_slice(self, n_executions: int, round_index: int) -> None:
        """Cheap per-slice preparation for interleaved execution.

        Default: falls back to the full per-run preparation. Subclasses that allocate
        persistently in `prepare_suite` override this with a cheap variant (e.g. input
        pool slot selection) so the gap between timed regions stays negligible.
        """
        self._prepare_benchmark(n_executions)

    def _prepare_benchmark(self, n_executions: int) -> None:  # noqa: B027 -- optional hook, deliberately non-abstract
        """Prepare a timed run of `n_executions` executions (e.g. set up data).

        The default does nothing; subclasses that need fresh data for every run override it.
        """

    @abstractmethod
    def _run_benchmark(self, n_executions: int) -> None:
        """Run the timed code `n_executions` times. All time spent in this method is measured."""
        ...
