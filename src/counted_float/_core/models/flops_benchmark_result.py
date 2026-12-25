"""This module defines the result of the flops benchmark."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import field_serializer, field_validator

from .base import JsonReprModel
from .flop_type import FlopType, normalize_flop_type_keyed_dict, serialize_flop_type_keyed_dict
from .flop_weights import FlopWeights
from .flops_benchmark_meta_data import BenchmarkSettings, SystemInfo
from .flops_benchmark_type import FlopsBenchmarkType
from .micro_benchmark_result import Quantiles

if TYPE_CHECKING:
    from pydantic import FieldSerializationInfo


# ==================================================================================================
#  FlopsBenchmarkResults
# ==================================================================================================
class FlopsBenchmarkResults(JsonReprModel):
    """A `FlopsBenchmarkResults` object holds the timings of all benchmark probes, and the latency per flop type.

    All times are in clock cycles of the CPU, or in nanoseconds if the clock frequency was unknown.

    Attributes:
        system: The machine on which the benchmark ran.
        benchmark_settings: The settings of the run.
        n_cycles_per_op: The timing of each probe per array element, as quantiles over all recorded runs of
            the probe.
        estimated_flop_latencies: The latency of each flop type that the probes measure.
    """

    # --------------------------------------------------------------------------
    #  Fields
    # --------------------------------------------------------------------------
    system: SystemInfo
    benchmark_settings: BenchmarkSettings

    n_cycles_per_op: dict[FlopsBenchmarkType, Quantiles]
    estimated_flop_latencies: dict[FlopType, float]

    # --------------------------------------------------------------------------
    #  Serialization
    # --------------------------------------------------------------------------
    @field_validator("estimated_flop_latencies", mode="before")
    @classmethod
    def normalize_latency_keys(cls, v: object) -> object:
        """Replace the names of flop types by flop types; an unknown name raises a ValueError."""
        return normalize_flop_type_keyed_dict(v, null_to_nan=False)

    @field_serializer("estimated_flop_latencies")
    def serialize_latencies(self, latencies: dict[FlopType, float], info: FieldSerializationInfo) -> dict[str, float]:
        """Write the names of the flop types as keys, or their labels when the model is printed."""
        return serialize_flop_type_keyed_dict(latencies, info)

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def flop_weights(self) -> FlopWeights:
        """Return the flop weights that follow from the latencies."""
        return FlopWeights.from_abs_flop_costs(self.estimated_flop_latencies)
