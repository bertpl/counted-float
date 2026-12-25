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

    # The arity probes read a window of elements behind the current index via negative offsets
    # (the widest, the arity-8 sumprod form, reaches 15 back), so arrays below this size would
    # index out of bounds — an IndexError in pure Python, a silent out-of-bounds read under
    # numba's default unchecked indexing.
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
            array_size: The number of input values per probe.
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
        """Run the entire flops benchmark suite and return its results.

        All benchmarks run round-robin interleaved (see InterleavedBenchmarkRunner): each
        measurement round runs every benchmark for one ~t_slice_target_ms slice, in an
        order re-shuffled per round, so machine-wide disturbances cancel when a latency formula
        subtracts the timing of one probe from that of another.

        Per-benchmark latency is estimated from the q10 (10% quantile) of its recorded slices.
        Contention only ever adds time, so a low quantile approaches the uncontended latency.
        The minimum is not used, because a single CPU-frequency sample that is too low would make
        1 slice look too fast in cycles.

        Progress goes to the shared benchmark console (silenced via output_quiet).

        If the CPU frequency is unavailable, the run issues a `RuntimeWarning` and reports nanoseconds,
        not cycles.

        Raises:
            RuntimeError: If the C math library, which some probes call directly, is not found.
        """
        # a missing CPU-frequency reading makes the ns->cycles conversion fall back to 1 GHz
        # (see convert_nsecs_to_cycles), so the reported per-op "cycle" figures are then really
        # nanoseconds — surface that; only the derived flop-weight ratios (scale-invariant) stay valid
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

        # run actual benchmarks (round-robin interleaved)
        runner = InterleavedBenchmarkRunner(
            benchmarks=self._create_benchmarks(),
            t_slice_target_ms=self.t_slice_target_ms,
            n_rounds_measure=self.n_rounds_measure,
            n_rounds_warmup=self.n_rounds_warmup,
            seed=self.seed,
            # absolute per-op cost is this suite's deliverable, so it is the caller that wants cycles —
            # and the one that accepts the fallback clock when the real one cannot be read, having
            # warned about it above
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

        # put results in appropriate format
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
