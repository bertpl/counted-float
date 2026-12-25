"""This module averages the flop weights of many CPUs, at each level of a hierarchy.

The levels include the CPU family and the architecture, such as x86.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from counted_float._core.models import FlopWeights

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True)
class FlopWeightsTree:
    """A flop weights tree is 1 node of the hierarchy of source files, with all nodes below it.

    The hierarchy follows the dotted keys of the source files: the key 'x86.intel.my_cpu' stands for
    the node 'my_cpu' below the node 'intel', which is below the node 'x86'.

    A leaf holds the weights of 1 source file. A branch holds the geometric mean of its children's
    weights, so every child counts equally, however many source files lie below it.

    Missing weights are imputed at every branch, because a mean over only the known ones would be
    biased toward the sources with more complete data.
    """

    name: str
    weights: FlopWeights
    children: tuple[FlopWeightsTree, ...] = ()

    # --------------------------------------------------------------------------
    #  Factory methods
    # --------------------------------------------------------------------------
    @classmethod
    def from_flat_dict(cls, name: str, weights_by_key: Mapping[str, FlopWeights]) -> FlopWeightsTree:
        """Build a tree from a mapping of dotted keys to weights, with 1 level per key part.

        Children are sorted by name, so the tree does not depend on the order of the keys.

        Args:
            name: Name of the root node.
            weights_by_key: Non-empty mapping from dotted keys to weights. The first part of a key names a
                child of the root. A node is either a leaf or a branch, so no key may be the parent of
                another, such as 'a' and 'a.b'. The key '' stands for the root itself, so it is only
                allowed as the only key.
        """
        if weights_by_key.keys() == {""}:
            return cls(name=name, weights=weights_by_key[""])
        else:
            weights_by_sub_key_by_child: dict[str, dict[str, FlopWeights]] = {}
            for key, weights in weights_by_key.items():
                child_name, _, sub_key = key.partition(".")
                weights_by_sub_key_by_child.setdefault(child_name, {})[sub_key] = weights
            children = tuple(
                cls.from_flat_dict(child_name, weights_by_sub_key)
                for child_name, weights_by_sub_key in sorted(weights_by_sub_key_by_child.items())
            )
            return cls(
                name=name,
                weights=FlopWeights.as_geo_mean(child.weights for child in children),
                children=children,
            )
