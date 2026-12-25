"""This module defines the class that holds the number of flops of each type."""

from __future__ import annotations

import dataclasses
from copy import copy as shallow_copy
from typing import TYPE_CHECKING

from .flop_type import FlopType

if TYPE_CHECKING:
    from .flop_weights import FlopWeights


@dataclasses.dataclass(slots=True)
class FlopCounts:
    """A `FlopCounts` object holds the number of counted flops per flop type.

    Counting adds to these numbers at every counted operation, so each flop type has a field of its own:
    adding to a field is faster than adding to an entry of a dict.

    Unlike `FlopWeights`, this class is not a pydantic model, because the package doesn't read counts from
    files or write them to files.
    """

    # --------------------------------------------------------------------------
    #  Count fields
    # --------------------------------------------------------------------------
    ABS: int = 0
    MINUS: int = 0
    COPYSIGN: int = 0
    COMP: int = 0
    RND: int = 0
    F2I: int = 0
    I2F: int = 0
    ADD: int = 0
    SUB: int = 0
    MUL: int = 0
    DIV: int = 0
    FMA: int = 0
    SQRT: int = 0
    CBRT: int = 0
    EXP: int = 0
    EXP2: int = 0
    EXP10: int = 0
    LOG: int = 0
    LOG2: int = 0
    LOG10: int = 0
    POW: int = 0
    SIN: int = 0
    COS: int = 0
    TAN: int = 0
    ASIN: int = 0
    ACOS: int = 0
    ATAN: int = 0
    ATAN2: int = 0
    HYPOT: int = 0
    HYPOT_XARG: int = 0
    EXPM1: int = 0
    LOG1P: int = 0
    FMOD: int = 0
    REMAINDER: int = 0
    SINH: int = 0
    COSH: int = 0
    TANH: int = 0
    ASINH: int = 0
    ACOSH: int = 0
    ATANH: int = 0
    DIST: int = 0
    DIST_XARG: int = 0
    SUMPROD: int = 0
    SUMPROD_XELEM: int = 0
    GAMMA: int = 0
    LGAMMA: int = 0
    ERF: int = 0
    ERFC: int = 0

    # --------------------------------------------------------------------------
    #  Math
    # --------------------------------------------------------------------------
    def __add__(self, other: FlopCounts) -> FlopCounts:
        """Return the sum of 2 sets of counts, per flop type."""
        return FlopCounts(**{attr: getattr(self, attr) + getattr(other, attr) for attr in _FIELD_NAMES})

    def __sub__(self, other: FlopCounts) -> FlopCounts:
        """Return the difference of 2 sets of counts, per flop type; a difference can be negative."""
        return FlopCounts(**{attr: getattr(self, attr) - getattr(other, attr) for attr in _FIELD_NAMES})

    # --------------------------------------------------------------------------
    #  Dictionary and totals
    # --------------------------------------------------------------------------
    def as_dict(self, nonzero_only: bool = False) -> dict[FlopType, int]:
        """Return the counts as a dictionary with a `FlopType` per key.

        Args:
            nonzero_only: When True, leave out the flop types that were not counted.
        """
        counts = {flop_type: getattr(self, flop_type.name) for flop_type in FlopType}
        if nonzero_only:
            return {flop_type: count for flop_type, count in counts.items() if count}
        else:
            return counts

    def total_count(self) -> int:
        """Return the sum of the counts of all flop types."""
        return sum(getattr(self, attr) for attr in _FIELD_NAMES)

    def total_weighted_cost(self, weights: FlopWeights | None = None) -> float:
        """Return the sum of all counts, each multiplied by the weight of its flop type.

        A missing weight is NaN, and makes the result NaN if its flop type was counted.

        Args:
            weights: The weights to use. If omitted, these are the active weights (see
                `counted_float.config.get_active_flop_weights`).
        """
        if weights is None:
            # This import sits inside the function, because the `weights` package imports `models`: at module
            # level, the import would be circular.
            from counted_float._core.weights import get_active_flop_weights

            weights = get_active_flop_weights()

        # A count of 0 is skipped, because 0 * nan is nan: a missing weight would then make the total NaN even
        # when its flop type was not counted.
        return sum(
            count * weights.weights[flop_type] for flop_type in FlopType if (count := getattr(self, flop_type.name))
        )

    # --------------------------------------------------------------------------
    #  Rendering
    # --------------------------------------------------------------------------
    def __str__(self) -> str:
        """Return the counts that are not 0, in the form of a call of the constructor.

        `repr()` also includes the counts that are 0.
        """
        nonzero = ", ".join(
            f"{flop_type.name}={count}" for flop_type in FlopType if (count := getattr(self, flop_type.name))
        )
        return f"FlopCounts({nonzero})"

    def show(self, weights: FlopWeights | None = None) -> None:
        """Print the counts that are not 0, followed by the total.

        Args:
            weights: If given, each line also shows the weight and the weighted cost of the flop type, and the
                last line the total weighted cost. If omitted, only the counts are printed, and the active
                weights are not used.
        """
        # `FlopWeights.show()` uses the same width, so that the 2 outputs line up.
        name_pad = 4 + max(len(flop_type.long_name()) for flop_type in FlopType) + 2
        print("{")
        for flop_type in FlopType:
            count = getattr(self, flop_type.name)
            if not count:
                continue
            line = f"    {flop_type.long_name()}".ljust(name_pad) + f": {count:>6}"
            if weights is not None:
                weight = weights.weights[flop_type]
                line += f"  x {weight:8.3f}  = {count * weight:10.3f}"
            print(line)
        total_line = f"    {'total'}".ljust(name_pad) + f": {self.total_count():>6}"
        if weights is not None:
            total_line += f"  {'':10}  = {self.total_weighted_cost(weights):10.3f}"
        print(total_line)
        print("}")

    # --------------------------------------------------------------------------
    #  Explanations
    # --------------------------------------------------------------------------
    def note(self, rationale: str) -> None:
        """Do nothing with the explanation of the next flop.

        Code that counts a flop by a rule that is not obvious calls this method first, at every verbosity
        level. Only `FlopCountsWithLogging`, which takes the place of this class at `Verbosity.INFO`, prints
        the explanation.

        Args:
            rationale: Short explanation of the rule that decides which flop is counted. Pass a constant
                string, because formatting a text would slow down the counting.
        """

    # --------------------------------------------------------------------------
    #  Other
    # --------------------------------------------------------------------------
    def reset(self) -> None:
        """Set all counts to 0."""
        for attr in _FIELD_NAMES:
            setattr(self, attr, 0)

    def copy(self) -> FlopCounts:
        """Return an independent copy of these counts."""
        # A shallow copy is independent, because all fields are ints. It is faster than a deep copy.
        return shallow_copy(self)

    @classmethod
    def field_names(cls) -> list[str]:
        """Return the names of the count fields, which are the names of the flop types."""
        return list(_FIELD_NAMES)


# The names are read once, because `dataclasses.fields()` is slow for code that runs each time that counts are
# read.
_FIELD_NAMES: tuple[str, ...] = tuple(field.name for field in dataclasses.fields(FlopCounts))
