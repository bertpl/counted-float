"""This package times pieces of code, for the flops benchmark and for the evaluation of the counting overhead.

It needs no extra. It measures time only, unless `InterleavedBenchmarkRunner` receives a function that returns
the CPU frequency. The results then also hold clock cycles.
"""

from .contiguous_runner import ContiguousBenchmarkRunner
from .interleaved_runner import InterleavedBenchmarkRunner, SliceController
from .micro_benchmark import MicroBenchmark
from .output import console, output_quiet
