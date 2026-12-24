from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from counted_float._core.models import FlopWeights

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True)
class FlopWeightsTree:
    """A node of the hierarchy that the keys of the source files define, with all nodes below it.

    A leaf holds the weights of 1 source file. A branch holds the geometric mean of its children's
    weights, so every child counts equally, however many source files lie below it. Missing weights
    are imputed at every branch, because a mean over only the known ones would be biased toward the
    sources with more complete data.
    """

    name: str
    weights: FlopWeights
    children: tuple[FlopWeightsTree, ...] = ()

    @property
    def is_leaf(self) -> bool:
        """Return True if this node holds the weights of a single source file."""
        return not self.children

    # --------------------------------------------------------------------------
    #  Factory methods
    # --------------------------------------------------------------------------
    @classmethod
    def from_flat_dict(cls, name: str, weights_by_key: Mapping[str, FlopWeights]) -> FlopWeightsTree:
        """Build a tree from weights by dotted key, with 1 level per key part.

        Children are sorted by name, so the tree does not depend on the order of the keys.

        Args:
            name: Name of the root node.
            weights_by_key: Weights by key relative to the root, at least 1. The key '' stands for the
                root itself.
        """
        if weights_by_key.keys() == {""}:
            return cls(name=name, weights=weights_by_key[""])
        else:
            weights_by_key_by_child: dict[str, dict[str, FlopWeights]] = {}
            for key, weights in weights_by_key.items():
                child_name, _, sub_key = key.partition(".")
                weights_by_key_by_child.setdefault(child_name, {})[sub_key] = weights
            children = tuple(
                cls.from_flat_dict(child_name, weights_by_sub_key)
                for child_name, weights_by_sub_key in sorted(weights_by_key_by_child.items())
            )
            return cls(
                name=name,
                weights=FlopWeights.as_geo_mean(child.weights for child in children),
                children=children,
            )
