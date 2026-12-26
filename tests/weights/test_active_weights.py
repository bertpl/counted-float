import subprocess
import sys
import textwrap
from unittest.mock import Mock

import pytest

from counted_float._core.models import FlopType, FlopWeights
from counted_float._core.weights import (
    active_weights,
    builtin_weights,
    get_active_flop_weights,
    set_active_flop_weights,
)


@pytest.fixture(autouse=True)
def restore_active_flop_weights():
    """Restore the active weights after each test, because they are shared by the whole process."""
    previous_weights = get_active_flop_weights()
    yield
    set_active_flop_weights(previous_weights)


def test_get_active_flop_weights_returns_the_last_set_weights():
    # --- arrange ----------------------
    dummy_flop_weights_1 = FlopWeights(weights={flop_type: i for i, flop_type in enumerate(FlopType, start=1)})
    dummy_flop_weights_2 = FlopWeights(weights={flop_type: i for i, flop_type in enumerate(FlopType, start=2)})

    # --- act --------------------------
    flop_weights_a = get_active_flop_weights()
    set_active_flop_weights(dummy_flop_weights_1)
    flop_weights_b = get_active_flop_weights()
    set_active_flop_weights(dummy_flop_weights_2)
    flop_weights_c = get_active_flop_weights()

    # --- assert -----------------------
    assert flop_weights_a != flop_weights_b
    assert flop_weights_b != flop_weights_c
    assert flop_weights_b == dummy_flop_weights_1
    assert flop_weights_c == dummy_flop_weights_2


def test_get_active_flop_weights_returns_a_defensive_copy():
    # --- act --------------------------
    flop_weights = get_active_flop_weights()
    flop_weights.weights[FlopType.ADD] = -12345.0  # mutate the returned object

    # --- assert -----------------------
    assert get_active_flop_weights().weights[FlopType.ADD] != -12345.0


def test_bare_import_does_not_parse_builtin_data():
    # default consensus weights derive from every built-in data file, which is far too
    # expensive to pay at import time; that work must happen lazily on first weights access
    code = textwrap.dedent(
        """
        import sys
        opened = []
        def hook(event, args):
            if event == "open" and "counted_float/data" in str(args[0]).replace(chr(92), "/"):
                opened.append(str(args[0]))
        sys.addaudithook(hook)
        import counted_float
        sys.exit(1 if opened else 0)
        """
    )
    result = subprocess.run([sys.executable, "-c", code], check=False)  # noqa: S603 -- fixed args, no user input
    assert result.returncode == 0, "importing counted_float opened built-in data files"


def test_set_active_flop_weights_stores_a_copy():
    # --- arrange ----------------------
    weights = FlopWeights(weights=dict.fromkeys(FlopType, 1.0))

    # --- act --------------------------
    set_active_flop_weights(weights)
    weights.weights[FlopType.ADD] = 999.0  # mutate the caller's instance after configuring

    # --- assert -----------------------
    assert get_active_flop_weights().weights[FlopType.ADD] == 1.0


def test_flop_weights_default_is_computed_lazily_and_cached(monkeypatch):
    """The default weights are computed at the first request, and not again at the second."""
    # --- arrange ----------------------
    monkeypatch.setattr(active_weights, "_active_weights", None)  # simulate that no weights were set yet
    builtin_weights._get_builtin_flop_weights_cached.cache_clear()  # simulate that no weights were requested yet
    get_flop_weights = Mock(wraps=builtin_weights.BuiltInData.get_flop_weights)
    monkeypatch.setattr(builtin_weights.BuiltInData, "get_flop_weights", get_flop_weights)

    # --- act --------------------------
    first = get_active_flop_weights()
    second = get_active_flop_weights()

    # --- assert -----------------------
    assert isinstance(first, FlopWeights)
    assert first == second
    get_flop_weights.assert_called_once_with(key_filter="")


def test_get_active_flop_weights_keeps_weights_that_are_set_at_the_same_moment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Weights that another thread sets while the default weights load are not replaced by the default ones."""
    # --- arrange ----------------------
    weights = FlopWeights(weights=dict.fromkeys(FlopType, 7.0))
    get_default_weights = active_weights.get_default_consensus_flop_weights

    def get_default_weights_while_others_are_set() -> FlopWeights:
        """Load the default weights, set other weights, and then return the default weights."""
        default_weights = get_default_weights()
        set_active_flop_weights(weights)
        return default_weights

    monkeypatch.setattr(active_weights, "_active_weights", None)  # simulate that no weights were set yet
    monkeypatch.setattr(active_weights, "get_default_consensus_flop_weights", get_default_weights_while_others_are_set)

    # --- act --------------------------
    get_active_flop_weights()

    # --- assert -----------------------
    assert get_active_flop_weights() == weights
