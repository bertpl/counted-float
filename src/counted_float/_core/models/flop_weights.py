"""This module defines the class that holds the weight of each flop type."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from pydantic import field_serializer, field_validator

from counted_float._core.utils import (
    RoundingMode,
    geo_mean,
    impute_missing_data,
    require_supported_rounding_mode,
    round_number,
)

from .base import JsonReprModel
from .flop_type import FlopType, normalize_flop_type_keyed_dict, serialize_flop_type_keyed_dict

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from pydantic import FieldSerializationInfo


class FlopWeights(JsonReprModel):
    """A `FlopWeights` object holds the weight of each flop type: its cost relative to that of an addition.

    `FlopCounts.total_weighted_cost` multiplies the counts by these weights. A weight that is not known is
    NaN, for example because a spec sheet doesn't give the latency of an instruction.
    """

    weights: dict[FlopType, float | int]

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def round(self, mode: RoundingMode = "10%") -> FlopWeights:
        """Return a copy with rounded weights; missing weights stay missing.

        Args:
            mode: How to round.

                - "10%": to the closest of a series of values with at most 2 significant digits, such as 1.2
                  for 1.234 and 120 for 123.4
                - "nearest_int": to the nearest whole number, but at least 1

        Raises:
            ValueError: If `mode` is any other value, None included.
        """
        require_supported_rounding_mode(mode)
        if mode == "nearest_int":
            return self._map_present_weights(lambda weight: max(1, round(weight)))
        else:
            return self._map_present_weights(lambda weight: round_number(weight, mode="10%"))

    def has_missing_data(self) -> bool:
        """Return whether the weight of any flop type is missing."""
        return any(math.isnan(v) for v in self.weights.values())

    def get_sorted_flop_types(self) -> list[FlopType]:
        """Return the flop types in ascending order of their weights.

        Flop types with equal weights are sorted by name. Those with a missing weight come last, also sorted
        by name.
        """
        return sorted(
            self.weights.keys(),
            key=lambda ft: (
                math.isnan(self.weights[ft]),
                0.0 if math.isnan(self.weights[ft]) else self.weights[ft],
                ft.name,
            ),
        )

    # --------------------------------------------------------------------------
    #  Validation
    # --------------------------------------------------------------------------
    @field_validator("weights", mode="before")
    @classmethod
    def normalize_keys_and_missing_weights(cls, v: object) -> object:
        """Replace the names of flop types by flop types, and None by NaN.

        This validator reads back what `serialize_weights` wrote: JSON has no NaN, so pydantic writes a
        missing weight as null. An unknown name raises a ValueError.
        """
        return normalize_flop_type_keyed_dict(v, null_to_nan=True)

    @field_validator("weights")
    @classmethod
    def ensure_all_flop_types_present(cls, v: dict[FlopType, float | int]) -> dict[FlopType, float | int]:
        """Add each flop type that has no weight, with NaN as its weight."""
        for flop_type in FlopType:
            if flop_type not in v:
                v[flop_type] = math.nan
        return v

    @field_serializer("weights")
    def serialize_weights(
        self, weights: dict[FlopType, float | int], info: FieldSerializationInfo
    ) -> dict[str, float | int]:
        """Write the names of the flop types as keys, or their labels when the model is printed."""
        return serialize_flop_type_keyed_dict(weights, info)

    # --------------------------------------------------------------------------
    #  Printing
    # --------------------------------------------------------------------------
    def show(self) -> None:
        """Print the weights in ascending order, with the missing ones last."""
        print("{")
        # Each line starts with 4 spaces and a name, padded so that the colons line up.
        name_pad = 4 + max(len(flop_type.long_name()) for flop_type in FlopType) + 2
        for flop_type in self.get_sorted_flop_types():
            weight = self.weights[flop_type]
            if isinstance(weight, float):
                print(f"    {flop_type.long_name()}".ljust(name_pad) + f": {weight:9.5f}")
            else:
                print(f"    {flop_type.long_name()}".ljust(name_pad) + f": {weight:>4}")
        print("}")

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    def _map_present_weights(self, fn: Callable[[float | int], float | int]) -> FlopWeights:
        """Return a copy in which `fn` is applied to each weight that is not missing."""
        return FlopWeights(
            weights={
                flop_type: (weight if math.isnan(weight) else fn(weight)) for flop_type, weight in self.weights.items()
            },
        )

    # --------------------------------------------------------------------------
    #  Factory methods
    # --------------------------------------------------------------------------
    @classmethod
    def as_geo_mean(cls, all_flop_weights: Iterable[FlopWeights], fill_missing_data: bool = True) -> FlopWeights:
        """Return the geometric mean of several sets of weights, per flop type.

        Args:
            all_flop_weights: The sets of weights, at least 1.
            fill_missing_data: What happens to a weight that is missing in some of the sets.

                - True: the weight is estimated first, from the other weights in its set and the weights of
                  its flop type in the other sets. If there is more than 1 set, and a weight is missing
                  in any of them, all known weights must be finite and positive.
                - False: the mean of its flop type is missing too, or 0 if another weight of that flop
                  type is 0.

                In both cases, the mean is missing for a flop type whose weight is missing in all sets.

        Raises:
            ValueError: In each of these cases:

                - There are no sets of weights.
                - A weight is negative.
                - A weight is 0 or infinite while missing weights are estimated.
        """
        # --- prep -------------------------------
        all_flop_weights = list(all_flop_weights)

        # the matrix has a row per flop type, and a column per set of weights
        flop_types = list(FlopType)
        w = [[float(fw.weights[flop_type]) for fw in all_flop_weights] for flop_type in flop_types]

        # --- fill missing data ------------------
        if fill_missing_data and (len(all_flop_weights) > 1) and any(fw.has_missing_data() for fw in all_flop_weights):
            w = impute_missing_data(w)

        # --- compute geo_mean -------------------
        return FlopWeights(
            weights={
                # the mean of a row is NaN if 1 of its values is NaN
                flop_type: geo_mean(w[i])
                for i, flop_type in enumerate(flop_types)
            }
        )

    @classmethod
    def from_abs_flop_costs(cls, flop_costs: dict[FlopType, float]) -> FlopWeights:
        """Return weights computed from the absolute cost of each flop type, by dividing it by the cost of ADD.

        Args:
            flop_costs: The cost per flop type, in any unit, such as clock cycles or nanoseconds. A NaN cost
                gives a missing weight, and so does a flop type without a cost.

        Raises:
            ValueError: If the cost of ADD is missing, not finite or not positive, or if another cost is
                negative or infinite.
        """
        if FlopType.ADD not in flop_costs:
            raise ValueError(
                f"flop_costs must contain a {FlopType.ADD!r} entry: it is the reference operation "
                f"every other cost is normalized against."
            )
        ref_cost = flop_costs[FlopType.ADD]
        # A negative cost of ADD would change the sign of all other weights, while the weight of ADD would
        # still be 1.0.
        if not math.isfinite(ref_cost) or ref_cost <= 0:
            raise ValueError(
                f"the {FlopType.ADD!r} cost in flop_costs must be finite and positive, got {ref_cost}: "
                f"it is the reference operation every other cost is divided by."
            )

        # A negative cost would give a negative weight, so that counting that flop type lowers the total cost.
        # The costs from benchmarks and spec sheets are never negative, so this check is for costs from users.
        for flop_type, flop_cost in flop_costs.items():
            if math.isnan(flop_cost):
                continue
            if not math.isfinite(flop_cost) or flop_cost < 0:
                raise ValueError(
                    f"the {flop_type!r} cost in flop_costs must be finite and non-negative, got {flop_cost}."
                )

        return FlopWeights(
            weights={flop_type: flop_cost / ref_cost for flop_type, flop_cost in flop_costs.items()},
        )
