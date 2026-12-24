from counted_float._core.models import FlopWeights

from .builtin_weights import get_default_consensus_flop_weights

# None means that no weights were set or requested yet. The first request loads the default weights:
# loading them at import would slow it down for every user, and many never need them.
_active_weights: FlopWeights | None = None


def set_active_flop_weights(weights: FlopWeights) -> None:
    """Set the weights for the flops used in the package.

    These weights will be used in any calculation of weighted flops, going forward. The package keeps
    a deep copy, so changing `weights` afterwards has no effect on it.
    """
    global _active_weights
    _active_weights = weights.model_copy(deep=True)


def get_active_flop_weights() -> FlopWeights:
    """Get the currently configured flop weights.

    Returns a fresh deep copy, deliberately: the returned object is yours to inspect or modify
    without reconfiguring the package. Mutating it therefore has no effect on what gets counted —
    to change the active weights, pass the modified instance to set_active_flop_weights().
    """
    global _active_weights
    # this needs no lock: 2 threads that both find None compute the same default weights
    if _active_weights is None:
        _active_weights = get_default_consensus_flop_weights()
    return _active_weights.model_copy(deep=True)
