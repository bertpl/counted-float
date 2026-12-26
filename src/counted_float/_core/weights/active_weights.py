"""This module holds the active flop weights, which all code in the process shares."""

from counted_float._core.models import FlopWeights

from .builtin_weights import get_default_consensus_flop_weights

# None means that no weights were set yet, so that the default weights apply. They are loaded at the first
# request: loading them during the import would make the import slower for every user, and many never need them.
_active_weights: FlopWeights | None = None


def set_active_flop_weights(weights: FlopWeights) -> None:
    """Set the active flop weights, which apply to every weighted flop count without weights of its own.

    The package keeps a deep copy, so changing `weights` afterward has no effect on that copy.
    """
    global _active_weights
    _active_weights = weights.model_copy(deep=True)


def get_active_flop_weights() -> FlopWeights:
    """Get the flop weights that were set last, or the default consensus weights if none were set.

    The returned object is a fresh deep copy, so changing it has no effect on the package. To change
    the active weights, pass the modified copy to set_active_flop_weights().
    """
    weights = _active_weights  # read the variable once, because another thread can set it at any moment
    if weights is None:
        # Don't store the default weights in `_active_weights`: they could replace weights that another thread sets
        # at the same moment. `get_default_consensus_flop_weights` caches them, and returns a fresh copy.
        return get_default_consensus_flop_weights()
    else:
        return weights.model_copy(deep=True)
