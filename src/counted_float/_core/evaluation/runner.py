"""This module holds the function that evaluates the counting overhead."""

from counted_float._core.micro_benchmarking import ContiguousBenchmarkRunner, console, output_quiet
from counted_float._core.models import FlopType

from .per_flop_overhead import PerFlopTypeLoop, excluded_flop_types, per_flop_type_specs
from .practical_workload import PRACTICAL_WORKLOAD_LABEL, BisectionWorkload
from .results import CountingOverheadResults, ExcludedFlopType, PerFlopTypeOverhead


def evaluate_counting_overhead(t_target_sec: float = 0.1, verbose: bool = True) -> CountingOverheadResults:
    """Measure how much slower code runs with `CountedFloat` values than with plain floats.

    The evaluation measures the overhead of each flop type that can be measured on its own, and then that of a
    practical workload, a bisection.

    Args:
        t_target_sec: Target time per timed run, in seconds. Each flop type takes many runs, so the evaluation
            takes a few minutes with the default.
        verbose: Whether to print the progress.
    """
    with output_quiet(not verbose):
        console.print("-" * 120, soft_wrap=True)
        console.print("Evaluating counting overhead...")
        console.print()

        # --- per-flop-type loops ----------------
        excluded = excluded_flop_types()
        per_flop_type: list[PerFlopTypeOverhead] = []
        for spec in per_flop_type_specs():
            pool_float = spec.make_pool(False)
            pool_counted = spec.make_pool(True)
            result_float = ContiguousBenchmarkRunner(
                PerFlopTypeLoop(
                    name=f"{spec.flop_type.name} [float]",
                    loop=spec.loop,
                    pool=pool_float,
                    in_counting_context=False,
                ),
                n_runs_total=20,
                n_runs_warmup=5,
                n_seconds_per_run_target=t_target_sec,
            ).run()
            result_counted = ContiguousBenchmarkRunner(
                PerFlopTypeLoop(
                    name=f"{spec.flop_type.name} [CountedFloat]",
                    loop=spec.loop,
                    pool=pool_counted,
                    in_counting_context=True,
                ),
                n_runs_total=20,
                n_runs_warmup=5,
                n_seconds_per_run_target=t_target_sec,
            ).run()
            per_flop_type.append(
                PerFlopTypeOverhead(
                    flop_type=spec.flop_type,
                    expression=spec.expression,
                    float_time_nsec=result_float.summary_stats_nsecs_per_exec().q50 / len(pool_float),
                    counted_float_time_nsec=result_counted.summary_stats_nsecs_per_exec().q50 / len(pool_counted),
                )
            )

        # --- practical workload -----------------
        result_float_bisection = ContiguousBenchmarkRunner(
            BisectionWorkload(in_counting_context=False),
            n_runs_total=50,
            n_runs_warmup=15,
            n_seconds_per_run_target=t_target_sec,
        ).run()
        result_counted_bisection = ContiguousBenchmarkRunner(
            BisectionWorkload(in_counting_context=True),
            n_runs_total=50,
            n_runs_warmup=15,
            n_seconds_per_run_target=t_target_sec,
        ).run()

        console.print("-" * 120, soft_wrap=True)
        console.print()

    return CountingOverheadResults(
        per_flop_type=per_flop_type,
        excluded_flop_types=[
            ExcludedFlopType(flop_type=flop_type, reason=excluded[flop_type])
            for flop_type in FlopType
            if flop_type in excluded
        ],
        practical_workload_label=PRACTICAL_WORKLOAD_LABEL,
        float_time_nsec=result_float_bisection.summary_stats_nsecs_per_exec().q50,
        counted_float_time_nsec=result_counted_bisection.summary_stats_nsecs_per_exec().q50,
    )
