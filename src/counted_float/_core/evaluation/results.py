"""This module defines the result of the evaluation of the counting overhead, and prints it."""

import math
from statistics import fmean

from counted_float._core.models import FlopType, JsonReprModel
from counted_float._core.utils import format_time_duration


# ==================================================================================================
#  Results per flop type
# ==================================================================================================
class PerFlopTypeOverhead(JsonReprModel):
    """A `PerFlopTypeOverhead` compares the time of 1 operation with and without counting, for 1 flop type.

    Both times are in nanoseconds per operation. They include the time of the loop around the operation, which
    is the same in both. For a fast operation on plain floats, that can be about half of the time.

    Attributes:
        flop_type: The flop type of the operation.
        expression: The operation as it stands in the timed loop.
        float_time_nsec: The time with plain floats.
        counted_float_time_nsec: The time with `CountedFloat` values.
    """

    flop_type: FlopType
    expression: str
    float_time_nsec: float
    counted_float_time_nsec: float

    def overhead_ratio(self) -> float:
        """Return how many times slower the counted operation is than the plain one."""
        return self.counted_float_time_nsec / self.float_time_nsec


class ExcludedFlopType(JsonReprModel):
    """An `ExcludedFlopType` names a flop type that was not measured, with the reason."""

    flop_type: FlopType
    reason: str


# ==================================================================================================
#  CountingOverheadResults
# ==================================================================================================
class CountingOverheadResults(JsonReprModel):
    """A `CountingOverheadResults` object holds the overhead per flop type, and that of a practical workload.

    Attributes:
        per_flop_type: The overhead of each flop type that was measured.
        excluded_flop_types: The other flop types.
        practical_workload_label: What the practical workload computes.
        float_time_nsec: The time per execution of the practical workload with plain floats.
        counted_float_time_nsec: The time per execution of the practical workload with `CountedFloat` values.
    """

    per_flop_type: list[PerFlopTypeOverhead]
    excluded_flop_types: list[ExcludedFlopType]
    practical_workload_label: str
    float_time_nsec: float
    counted_float_time_nsec: float

    def geomean_overhead_ratio(self) -> float:
        """Return the geometric mean of the overhead ratios of all measured flop types."""
        return math.exp(fmean(math.log(row.overhead_ratio()) for row in self.per_flop_type))

    def practical_overhead_ratio(self) -> float:
        """Return how many times slower the practical workload is with `CountedFloat` values than with plain floats."""
        return self.counted_float_time_nsec / self.float_time_nsec

    def show(self) -> None:
        """Print the overhead of each flop type, their mean overhead, and the overhead of the practical workload.

        The flop types that were not measured are listed with the reason.
        """
        # The names of the flop types have different lengths, so they are padded to keep the next columns
        # aligned.
        name_width = max(len(flop_type.long_name()) for flop_type in FlopType)
        print("Counting overhead per flop type (CountedFloat vs float, generic counting path):")
        for row in self.per_flop_type:
            t_float = format_time_duration(row.float_time_nsec)
            t_counted = format_time_duration(row.counted_float_time_nsec)
            print(
                f"  {row.flop_type.long_name():<{name_width}}  {row.expression:<28}: "
                f"{t_float:>12} -> {t_counted:>12}  = {row.overhead_ratio():7.1f}x"
            )
        if self.excluded_flop_types:
            print()
            print("Not measured:")
            for excluded in self.excluded_flop_types:
                print(f"  {excluded.flop_type.long_name():<{name_width}}  {excluded.reason}")
        print()
        print(f"Geomean overhead across measured flop types: {self.geomean_overhead_ratio():.1f}x")
        print()
        print(f"Practical workload: {self.practical_workload_label}")
        print(f"  float        : {format_time_duration(self.float_time_nsec)} / execution")
        print(f"  CountedFloat : {format_time_duration(self.counted_float_time_nsec)} / execution")
        print()
        print(f"CountedFloat is {self.practical_overhead_ratio():.1f}x slower than float on this workload")
