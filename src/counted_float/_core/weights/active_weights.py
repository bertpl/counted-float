from counted_float._core.models import FlopWeights

from .builtin_weights import get_default_consensus_flop_weights

# None means that no weights were set or requested yet. The first request loads the default weights:
# loading them during the import would make the import slower for every user, and many never need them.
_active_weights: FlopWeights | None = None


def set_active_flop_weights(weights: FlopWeights) -> None:
    """Set the flop weights that every weighted flop count uses, unless it is given its own.

    The package keeps a deep copy, so changing `weights` afterward has no effect on it.
    """
    global _active_weights
    _active_weights = weights.model_copy(deep=True)


def get_active_flop_weights() -> FlopWeights:
    """Get the currently configured flop weights.

    The returned object is a fresh deep copy, so changing it has no effect on the package. To change
    the active weights, pass the modified copy to set_active_flop_weights().
    """
    global _active_weights
    # No lock guards this. If 2 threads both find None, they load the same default weights. If another
    # thread sets weights during that load, the default weights can overwrite them.
    if _active_weights is None:
        _active_weights = get_default_consensus_flop_weights()
    return _active_weights.model_copy(deep=True)
