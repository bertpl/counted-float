"""This package gets and sets the active flop weights, and returns the built-in ones."""

from counted_float._core.weights import (
    get_active_flop_weights,
    get_builtin_flop_weights,
    get_default_consensus_flop_weights,
    set_active_flop_weights,
)

__all__ = [
    "get_active_flop_weights",
    "get_builtin_flop_weights",
    "get_default_consensus_flop_weights",
    "set_active_flop_weights",
]
