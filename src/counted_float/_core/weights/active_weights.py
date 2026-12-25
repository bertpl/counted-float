"""This module holds the active flop weights, which are 1 value for the whole process."""

from counted_float._core.models import FlopWeights

from .builtin_weights import get_default_consensus_flop_weights

# None means that no weights were set or requested yet. The first request loads the default weights:
# loading them during the import would make the import slower for every user, and many never need them.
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
    global _active_weights
    # The check and the load below run without a lock. If 2 threads both find None, they load the same
    # default weights. If another thread sets weights in the meantime, the default weights can overwrite
    # them.
    if _active_weights is None:
        _active_weights = get_default_consensus_flop_weights()
    return _active_weights.model_copy(deep=True)
