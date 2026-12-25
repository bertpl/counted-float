"""This module makes a benchmark of a probe and its input values."""

import random
from collections.abc import Callable

import numpy as np

from counted_float._core.micro_benchmarking import MicroBenchmark

from .array_generator import ArrayGenerator


class FlopsMicroBenchmark(MicroBenchmark):
    """A `FlopsMicroBenchmark` times 1 probe, which is a compiled loop over an array of input values.

    The probe reads the array `in_f`, and writes its results to `out_f`, so that the compiler can't remove the
    work. One execution is 1 pass over the whole array.

    The code of the probes, in the module `flops_probes`, and the array size are chosen for these reasons:

    - **Scalar instructions:** the loops are written so that the compiler can't process several elements at
      once, because the cost model prices scalar operations.
    - **Dependent operations:** each iteration needs the result of the previous one. Otherwise, the CPU would
      execute several of them at the same time, and the loop would not measure the latency of an operation.
    - **Array size:** a large array makes the time outside the loop negligible. A small one fits in the L1
      data cache, so that the speed of the memory doesn't matter.

    The probe BASELINE is an exception to the first 2: it only stores a constant, and no latency is computed
    from it.

    The timings are not accurate in absolute terms, because the speed of real code also depends on branches
    and memory access. They are meant for the relative costs of the flop types.
    """

    # A run consists of rounds, and each round runs every benchmark once, for a short time called a slice.
    # Each benchmark creates this number of input arrays in advance, and its slices use them in turn. The
    # inputs then differ between rounds, and no time is spent on creating an array before each slice.
    INPUT_POOL_SIZE = 4

    def __init__(self, name: str, size: int, array_init: ArrayGenerator, f: Callable[..., object]) -> None:
        """Create a benchmark for a probe.

        Args:
            name: Name of the benchmark, for printing.
            size: Number of values in each array.
            array_init: The array generator that creates the input values.
            f: The probe. It is called with the number of executions, the array size, and the arrays `in_f`,
                `out_f` and `out_i`.
        """
        super().__init__(name=name, single_execution=f"{size} iterations")
        self.size = size
        self.array_init = array_init
        self.f = f
        self.in_f: np.ndarray = np.zeros(size, dtype=float)
        self.input_pool: list[np.ndarray] = []
        self.out_f: np.ndarray = np.zeros(size, dtype=float)
        self.out_i: np.ndarray = np.zeros(size, dtype=int)

    def prepare_suite(self, rng: random.Random) -> None:
        """Create all input and output arrays, which are then used for the whole run.

        Creating arrays between the slices would change the contents of the caches just before a slice starts.
        """
        self.input_pool = [self.array_init.new_array(self.size, rng=rng) for _ in range(self.INPUT_POOL_SIZE)]
        self.out_f = np.zeros(self.size, dtype=float)
        self.out_i = np.zeros(self.size, dtype=int)

    def prepare_slice(self, n_executions: int, round_index: int) -> None:
        """Select the input array for this round."""
        self.in_f = self.input_pool[round_index % len(self.input_pool)]

    def _prepare_benchmark(self, n_executions: int) -> None:
        """Create a new input array and new output arrays."""
        self.in_f = self.array_init.new_array(self.size)
        self.out_f: np.ndarray = np.full(self.size, 0.0, dtype=float)
        self.out_i: np.ndarray = np.full(self.size, 0, dtype=int)

    def _run_benchmark(self, n_executions: int) -> None:
        """Call the probe, which passes over the input array `n_executions` times."""
        self.f(n_executions, self.size, self.in_f, self.out_f, self.out_i)
