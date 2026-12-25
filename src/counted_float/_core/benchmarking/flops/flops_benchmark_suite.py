"""This module runs all probes of the flops benchmark, and turns their timings into results."""

import warnings
from importlib.metadata import version

from counted_float._core.micro_benchmarking import InterleavedBenchmarkRunner
from counted_float._core.micro_benchmarking.output import console
from counted_float._core.models import (
    BenchmarkSettings,
    FlopsBenchmarkResults,
    FlopsBenchmarkType,
    Quantiles,
    SystemInfo,
)
from counted_float._core.utils import FALLBACK_CPU_FREQ_MHZ

from .cpu_freq import get_cpu_frequency_mhz_current
from .flops_micro_benchmark import FlopsMicroBenchmark
from .latency_estimation import estimate_flop_latencies
from .probe_registry import flops_probe_specs


class FlopsBenchmarkSuite:
    """The suite times all benchmark probes and estimates the latency of each flop type from the timings."""

    # Some probes also read earlier values of the input array, up to 15 positions back. In a smaller array,
    # the index of such an earlier value would lie outside the array. numba doesn't check that, so the probe
    # would read other memory without an error.
    MIN_ARRAY_SIZE = 16

    # --------------------------------------------------------------------------
    #  Constructor
    # --------------------------------------------------------------------------
    def __init__(
        self,
        *,
        array_size: int = 1000,
        t_slice_target_ms: float = 20.0,
        n_rounds_measure: int = 200,
        n_rounds_warmup: int = 3,
        seed: int | None = None,
    ) -> None:
        """Store the settings of the benchmark run.

        Args:
            array_size: The number of input values per probe. The 3 arrays of a probe take 24 bytes per value
                together, and should fit in the L1 data cache.
            t_slice_target_ms: The target duration of 1 slice, which is the time that a probe runs per round.
            n_rounds_measure: The number of recorded rounds.
            n_rounds_warmup: The number of rounds that run before the recorded ones.
            seed: A seed makes the inputs and the order of the probes in each round reproducible.

        Raises:
            ValueError: If `array_size` is below `MIN_ARRAY_SIZE`.
        """
        if array_size < self.MIN_ARRAY_SIZE:
            raise ValueError(
                f"array_size must be >= {self.MIN_ARRAY_SIZE}: the arity probes read up to "
                f"{self.MIN_ARRAY_SIZE - 1} elements behind the current index"
            )
        self.array_size = array_size
        self.t_slice_target_ms = t_slice_target_ms
        self.n_rounds_measure = n_rounds_measure
        self.n_rounds_warmup = n_rounds_warmup
        self.seed = seed

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def run(self) -> FlopsBenchmarkResults:
        """Run all probes, and return the timings and the latency of each flop type.

        The probes run in turn, in short slices (see `InterleavedBenchmarkRunner`), so that a disturbance of
        the machine cancels when a latency formula subtracts the timing of one probe from that of another.

        The timing of a probe is the 10% quantile (q10) of its slices. Other programs can only make a slice
        slower, so a low quantile is close to the undisturbed time.

        The minimum is not used, because the number of cycles is computed from the CPU frequency: a single
        frequency that is read too low would make 1 slice look too fast.

        Progress is printed to the shared benchmark console, which `output_quiet` silences.

        If the CPU frequency is not known, the results are in nanoseconds, not in clock cycles, and a
        `RuntimeWarning` says so.

        Raises:
            RuntimeError: If the C math library, which some probes call directly, is not found.
        """
        # Without a CPU frequency, the run uses FALLBACK_CPU_FREQ_MHZ, with which 1 cycle takes 1 ns.
        if get_cpu_frequency_mhz_current() is None:
            warnings.warn(
                "CPU frequency is unavailable; benchmark per-op figures are reported in nanoseconds, "
                "not cycles. The derived flop weights (ratios) are unaffected.",
                RuntimeWarning,
                stacklevel=2,
            )

        console.print()
        console.print(f"Running FLOPS benchmarks using counted-float {version('counted-float')} ...")
        n_slices = (self.n_rounds_measure + self.n_rounds_warmup) * len(FlopsBenchmarkType)
        console.print(
            f"(Expected duration: ~{n_slices * self.t_slice_target_ms / 1000:.0f}"
            f" seconds, plus jit compilation & calibration)"
        )
        console.print()

        runner = InterleavedBenchmarkRunner(
            benchmarks=self._create_benchmarks(),
            t_slice_target_ms=self.t_slice_target_ms,
            n_rounds_measure=self.n_rounds_measure,
            n_rounds_warmup=self.n_rounds_warmup,
            seed=self.seed,
            # the results are in clock cycles, so the runner needs the CPU frequency
            cpu_freq_source=lambda: get_cpu_frequency_mhz_current() or FALLBACK_CPU_FREQ_MHZ,
        )
        raw_results = runner.run()

        # Each probe executes its operations once per array element, so dividing by the array size gives the cycles
        # per element.
        q10s = {
            benchmark_type: result.get_cycles_per_exec_quantile(q=0.10) / self.array_size
            for benchmark_type, result in raw_results.items()
        }
        n_cycles_per_op = {
            benchmark_type: Quantiles(
                q10=q10s[benchmark_type],
                q25=result.get_cycles_per_exec_quantile(q=0.25) / self.array_size,
                q50=result.get_cycles_per_exec_quantile(q=0.50) / self.array_size,
                q75=result.get_cycles_per_exec_quantile(q=0.75) / self.array_size,
            )
            for benchmark_type, result in raw_results.items()
        }

        return FlopsBenchmarkResults(
            system=SystemInfo.from_system(),
            benchmark_settings=BenchmarkSettings(
                array_size=self.array_size,
                t_slice_target_ms=self.t_slice_target_ms,
                n_rounds_measure=self.n_rounds_measure,
                n_rounds_warmup=self.n_rounds_warmup,
                input_pool_size=FlopsMicroBenchmark.INPUT_POOL_SIZE,
                order_shuffled=True,
            ),
            n_cycles_per_op=n_cycles_per_op,
            estimated_flop_latencies=estimate_flop_latencies(q10s),
        )

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    def _create_benchmarks(self) -> dict[FlopsBenchmarkType, FlopsMicroBenchmark]:
        """Return a benchmark for each registered probe, in the order of the registry."""
        return {
            spec.benchmark_type: FlopsMicroBenchmark(
                name=str(spec.benchmark_type),
                size=self.array_size,
                f=spec.probe_function,
                array_init=spec.input_generator,
            )
            for spec in flops_probe_specs()
        }
