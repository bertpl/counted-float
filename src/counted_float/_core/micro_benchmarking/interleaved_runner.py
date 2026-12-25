"""This module runs several micro-benchmarks in turn, in short slices.

The results are meant to be subtracted from each other.

When benchmarks run one after the other, a disturbance of the machine can slow down one of them and not the
other. When they run in turn, the disturbance slows down all of them about equally, so that it cancels in the
difference.
"""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from rich.progress import BarColumn, MofNCompleteColumn, Progress, TaskID, TextColumn, TimeElapsedColumn

from counted_float._core.models import MicroBenchmarkResult

from .output import console

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from counted_float._core.models import SingleRunResult

    from .micro_benchmark import MicroBenchmark


# ==================================================================================================
#  SliceController
# ==================================================================================================
class SliceController:
    """A slice controller adapts the `n_executions` of 1 benchmark, so that each slice takes about the target time.

    - **During calibration,** at the start of a run, it adapts `n_executions` after every slice, by a factor
      of at most `MAX_ADJUST_FACTOR_CALIBRATION`. The calibration ends when 2 slices in a row are within
      `CALIBRATION_TOLERANCE` of the target.
    - **After that,** it adapts `n_executions` only after a slice that took less than `DEADBAND_LOW` or more
      than `DEADBAND_HIGH` times the target, by a factor of at most `MAX_ADJUST_FACTOR_CALIBRATED`. Small
      variations therefore don't change the next slices.

    The target is never shorter than the time of `N_MIN_EXECUTIONS` executions, so for a slow benchmark it is
    longer than the common target of all benchmarks. With only a few executions per slice, 1 execution more or
    less would change the time too much.
    """

    MAX_ADJUST_FACTOR_CALIBRATION = 10.0
    MAX_ADJUST_FACTOR_CALIBRATED = 2.0
    MAX_N_EXECUTIONS = 10**12  # this limit prevents an overflow, as in ContiguousBenchmarkRunner
    CALIBRATION_TOLERANCE = 0.2
    DEADBAND_LOW = 0.7
    DEADBAND_HIGH = 1.4
    N_MIN_EXECUTIONS = 32

    def __init__(self, t_slice_target_nsecs: float) -> None:
        """Create a controller that starts with 1 execution per slice.

        Args:
            t_slice_target_nsecs: The target time per slice, in nanoseconds, which all benchmarks share.
        """
        self.t_slice_common_target_nsecs = t_slice_target_nsecs
        self.n_executions = 1
        self.is_calibrated = False
        self._n_consecutive_on_target = 0
        self._t_per_exec_nsecs: float | None = None

    # --------------------------------------------------------------------------
    #  Properties
    # --------------------------------------------------------------------------
    @property
    def t_slice_target_nsecs(self) -> float:
        """Return the target time for this benchmark, at least the time of `N_MIN_EXECUTIONS` executions."""
        if self._t_per_exec_nsecs is None:
            return self.t_slice_common_target_nsecs
        else:
            return max(self.t_slice_common_target_nsecs, self.N_MIN_EXECUTIONS * self._t_per_exec_nsecs)

    @property
    def execution_floor_active(self) -> bool:
        """Return whether the target time is longer than the shared one, because of `N_MIN_EXECUTIONS`."""
        return self.t_slice_target_nsecs > self.t_slice_common_target_nsecs

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def record_slice(self, t_nsecs: float) -> None:
        """Adapt `n_executions` after a slice that took `t_nsecs` in total."""
        self._t_per_exec_nsecs = t_nsecs / self.n_executions
        target = self.t_slice_target_nsecs
        if not self.is_calibrated:
            if abs(t_nsecs - target) <= self.CALIBRATION_TOLERANCE * target:
                self._n_consecutive_on_target += 1
                if self._n_consecutive_on_target >= 2:
                    self.is_calibrated = True
            else:
                self._n_consecutive_on_target = 0
            self._rescale(self._adjust_factor(t_nsecs, target), max_factor=self.MAX_ADJUST_FACTOR_CALIBRATION)
        elif not (self.DEADBAND_LOW * target <= t_nsecs <= self.DEADBAND_HIGH * target):
            self._rescale(self._adjust_factor(t_nsecs, target), max_factor=self.MAX_ADJUST_FACTOR_CALIBRATED)

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    @staticmethod
    def _adjust_factor(t_nsecs: float, target: float) -> float:
        """Return the factor for `n_executions` with which a slice would take the target time.

        A slice of 0 ns is shorter than the clock can measure. The factor is then infinite, and `_rescale`
        limits it to the largest one that is allowed. This is normal for a fast benchmark with few executions,
        if the clock has a low resolution.
        """
        if t_nsecs <= 0.0:
            return math.inf
        else:
            return target / t_nsecs

    def _rescale(self, factor: float, max_factor: float) -> None:
        """Multiply `n_executions` by the factor, within the limits."""
        factor = max(1 / max_factor, min(max_factor, factor))
        self.n_executions = max(1, min(self.MAX_N_EXECUTIONS, int(self.n_executions * factor)))


# ==================================================================================================
#  InterleavedBenchmarkRunner
# ==================================================================================================
class InterleavedBenchmarkRunner[K]:
    """An interleaved runner runs several micro-benchmarks in turn, 1 slice of each per round.

    A run has 5 phases:

    1. **Setup:** `prepare_suite` of each benchmark is called once.
    2. **JIT:** each benchmark runs 1 execution, so that a function that numba compiles at its first call is compiled
       before the timing starts.
    3. **Calibration:** rounds that adapt `n_executions` of each benchmark to the target time per slice. They
       are not recorded, and there are at most `N_ROUNDS_CALIBRATION_MAX` of them. A benchmark that is not
       calibrated by then continues to adapt in the next phases.
    4. **Warmup:** rounds that bring the CPU to a stable temperature and frequency. They are recorded
       separately.
    5. **Measurement:** the recorded rounds.

    Each round runs the benchmarks in a new random order, so that a periodic disturbance doesn't always
    slow down the same benchmarks.
    """

    N_ROUNDS_CALIBRATION_MAX = 10

    def __init__(
        self,
        benchmarks: Mapping[K, MicroBenchmark],
        t_slice_target_ms: float = 20.0,
        n_rounds_measure: int = 200,
        n_rounds_warmup: int = 3,
        seed: int | None = None,
        cpu_freq_source: Callable[[], float | None] | None = None,
    ) -> None:
        """Create a runner.

        Args:
            benchmarks: The benchmarks to run, by a key that identifies each one in the results.
            t_slice_target_ms: Target time per slice, in milliseconds.
            n_rounds_measure: Number of recorded rounds.
            n_rounds_warmup: Number of warmup rounds.
            seed: A seed makes the inputs and the order of the benchmarks reproducible.
            cpu_freq_source: A function that returns the CPU frequency in MHz, or None if it is not known. It
                is called once per round. Without it, the results hold no clock cycles.
        """
        self.benchmarks = benchmarks
        self.t_slice_target_ms = t_slice_target_ms
        self.n_rounds_measure = n_rounds_measure
        self.n_rounds_warmup = n_rounds_warmup
        self.seed = seed
        self.cpu_freq_source = cpu_freq_source

    def run(self) -> dict[K, MicroBenchmarkResult]:
        """Run all phases, and return the timings of each benchmark by its key.

        Each round runs 1 slice of every benchmark. The calibration ends when every benchmark is calibrated,
        or after `N_ROUNDS_CALIBRATION_MAX` rounds. The warmup and the measurement then run the numbers of
        rounds that the constructor received, and only their timings are returned.
        """
        # Each purpose has its own random generator. The number of calibration rounds depends on the timings,
        # so with 1 generator for everything, the order in the later rounds would not be reproducible.
        master_rng = random.Random(self.seed)  # noqa: S311 -- reproducible benchmark scheduling, not crypto
        rng_pool, rng_calibration, rng_schedule = (
            random.Random(master_rng.random())  # noqa: S311 -- reproducible benchmark scheduling, not crypto
            for _ in range(3)
        )
        controllers = {key: SliceController(self.t_slice_target_ms * 1e6) for key in self.benchmarks}
        warmup_runs: dict[K, list[SingleRunResult]] = {key: [] for key in self.benchmarks}
        benchmark_runs: dict[K, list[SingleRunResult]] = {key: [] for key in self.benchmarks}

        with self._make_progress() as progress:
            # --- phase 1: setup -----------------
            task = progress.add_task("setup", total=len(self.benchmarks))
            for benchmark in self.benchmarks.values():
                benchmark.prepare_suite(rng_pool)
                self._advance(progress, task)

            # --- phase 2: JIT pass --------------
            task = progress.add_task("jit", total=len(self.benchmarks))
            cpu_freq_mhz = self._sample_cpu_freq_mhz()
            for key, benchmark in self.benchmarks.items():
                result = benchmark.run_slice(n_executions=1, round_index=0, cpu_freq_mhz=cpu_freq_mhz)
                controllers[key].record_slice(result.t_nsecs)
                self._advance(progress, task)

            # --- phase 3: calibration rounds ----
            task = progress.add_task("calibrate", total=self.N_ROUNDS_CALIBRATION_MAX)
            for round_index in range(self.N_ROUNDS_CALIBRATION_MAX):
                if all(c.is_calibrated for c in controllers.values()):
                    break
                self._run_round(rng_calibration, controllers, round_index, record_into=None)
                self._advance(progress, task)
            progress.update(task, completed=self.N_ROUNDS_CALIBRATION_MAX)  # the calibration usually ends early

            # --- phase 4: warmup rounds ---------
            task = progress.add_task("warmup", total=self.n_rounds_warmup)
            for round_index in range(self.n_rounds_warmup):
                self._run_round(rng_schedule, controllers, round_index, record_into=warmup_runs)
                self._advance(progress, task)

            # --- phase 5: measurement rounds ----
            task = progress.add_task("measure", total=self.n_rounds_measure)
            for round_index in range(self.n_rounds_measure):
                self._run_round(rng_schedule, controllers, round_index, record_into=benchmark_runs)
                self._advance(progress, task)

        # --- report + return --------------------
        floored = [str(key) for key, c in controllers.items() if c.execution_floor_active]
        if floored:
            console.print(f"note: minimum-executions floor was active for: {', '.join(floored)}")
        return {
            key: MicroBenchmarkResult(warmup_runs=warmup_runs[key], benchmark_runs=benchmark_runs[key])
            for key in self.benchmarks
        }

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    def _run_round(
        self,
        rng: random.Random,
        controllers: dict[K, SliceController],
        round_index: int,
        record_into: dict[K, list[SingleRunResult]] | None,
    ) -> None:
        """Run 1 slice of each benchmark, in a new random order.

        Args:
            rng: The random generator for the order.
            controllers: The controller of each benchmark, which receives the time of the slice.
            round_index: Number of the round within its phase.
            record_into: The lists to add the results to, or None to discard them.
        """
        keys = list(self.benchmarks.keys())
        rng.shuffle(keys)
        cpu_freq_mhz = self._sample_cpu_freq_mhz()  # all slices of the round use this frequency
        for key in keys:
            controller = controllers[key]
            result = self.benchmarks[key].run_slice(
                n_executions=controller.n_executions,
                round_index=round_index,
                cpu_freq_mhz=cpu_freq_mhz,
            )
            controller.record_slice(result.t_nsecs)
            if record_into is not None:
                record_into[key].append(result)

    def _sample_cpu_freq_mhz(self) -> float | None:
        """Return the current CPU frequency, or None if the runner has no `cpu_freq_source`."""
        return None if self.cpu_freq_source is None else self.cpu_freq_source()

    @staticmethod
    def _make_progress() -> Progress:
        """Create the progress display, with a bar per phase.

        rich normally repaints the display from a thread of its own, which could disturb a slice.
        `auto_refresh=False` prevents that, and `_advance` repaints the display between the slices.
        """
        # A quiet console prints nothing, so the display is disabled too. Disabling the display alone would
        # not be enough, because older versions of rich print an empty line for a disabled display.
        return Progress(
            TextColumn("{task.description:<9}"),
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            auto_refresh=False,
            disable=console.quiet,
            console=console,
        )

    @staticmethod
    def _advance(progress: Progress, task_id: TaskID, amount: int = 1) -> None:
        """Advance a phase's bar by `amount` and repaint it, because the bar does not refresh by itself."""
        progress.advance(task_id, amount)
        progress.refresh()
