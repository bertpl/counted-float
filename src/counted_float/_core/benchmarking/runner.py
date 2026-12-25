"""This module holds the function that runs the flops benchmark if the `benchmarking` extra is installed."""

from counted_float._core.compatibility import Capability
from counted_float._core.micro_benchmarking import console, output_quiet
from counted_float._core.models import FlopsBenchmarkResults


def run_flops_benchmark(
    t_slice_target_ms: float = 20.0,
    n_rounds_measure: int = 200,
    n_rounds_warmup: int = 3,
    seed: int | None = None,
    verbose: bool = True,
) -> FlopsBenchmarkResults:
    """Measure the cost of the flop types on this machine. This takes several minutes with the default settings.

    The benchmark times small loops, the probes, in turn: each round runs every probe once, for a short time.
    The time of a probe is the 10% quantile over the recorded rounds, because other programs can only slow a
    probe down. The cost of a flop type is computed from the times of a few probes.

    If psutil gives no CPU frequency, the results are in nanoseconds, not in clock cycles, and a
    `RuntimeWarning` says so. An error that psutil raises while it reads the frequency is passed on.

    Args:
        t_slice_target_ms: Target time that each probe runs per round, in milliseconds.
        n_rounds_measure: Number of recorded rounds.
        n_rounds_warmup: Number of rounds that run before the recorded ones.
        seed: A seed makes the inputs and the order of the probes in each round reproducible.
        verbose: Whether to print the progress.

    Raises:
        ImportError: If the `benchmarking` extra is not installed. The message says what to install.
        RuntimeError: If the C math library, which some probes call directly, is not found.
    """
    # The import sits inside the function, so that importing this module works without the extra. If the extra
    # is missing, `required()` raises an error that says what to install.
    with Capability.FLOPS_BENCHMARKING.required():
        from .flops import FlopsBenchmarkSuite

    with output_quiet(not verbose):
        benchmark_results = FlopsBenchmarkSuite(
            t_slice_target_ms=t_slice_target_ms,
            n_rounds_measure=n_rounds_measure,
            n_rounds_warmup=n_rounds_warmup,
            seed=seed,
        ).run()
        console.print()

    return benchmark_results
