"""This package times pieces of code, for the flops benchmark and for the evaluation of the counting overhead.

It needs no extra. By default, it measures time only. The flops benchmark also needs clock cycles, so it
passes a function that reads the CPU frequency.
"""

from .contiguous_runner import ContiguousBenchmarkRunner
from .interleaved_runner import InterleavedBenchmarkRunner, SliceController
from .micro_benchmark import MicroBenchmark
from .output import console, output_quiet
