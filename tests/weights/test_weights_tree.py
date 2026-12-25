import math

import pytest

from counted_float._core.models import FlopType, FlopWeights
from counted_float._core.weights.weights_tree import FlopWeightsTree


def test_from_flat_dict_builds_1_level_per_key_part():
    # --- arrange ----------------------
    # the keys are not sorted, but the children must be
    weights = FlopWeights(weights={FlopType.ADD: 1.0})
    weights_by_key = dict.fromkeys(["f", "a.e", "a.b.d", "a.b.c"], weights)

    # --- act --------------------------
    root = FlopWeightsTree.from_flat_dict("root", weights_by_key)

    # --- assert -----------------------
    a, f = root.children
    b, e = a.children
    c, d = b.children
    assert [node.name for node in (root, a, b, c, d, e, f)] == ["root", "a", "b", "c", "d", "e", "f"]
    assert [node.name for node in (root, a, b, c, d, e, f) if not node.children] == ["c", "d", "e", "f"]


def test_a_branch_averages_its_children_not_its_leaves():
    # --- arrange ----------------------
    add_weight_by_key = {"a.b.c": 8.0, "a.b.d": 2.0, "a.e": 16.0}
    weights_by_key = {key: FlopWeights(weights={FlopType.ADD: add}) for key, add in add_weight_by_key.items()}

    # --- act --------------------------
    root = FlopWeightsTree.from_flat_dict("root", weights_by_key)

    # --- assert -----------------------
    (a,) = root.children
    b, _ = a.children
    assert b.weights.weights[FlopType.ADD] == pytest.approx(math.sqrt(8.0 * 2.0))
    assert a.weights.weights[FlopType.ADD] == pytest.approx(math.sqrt(4.0 * 16.0))
    assert root.weights.weights[FlopType.ADD] == pytest.approx(8.0)


def test_a_branch_imputes_missing_weights():
    # --- arrange ----------------------
    # `b` has no weight for MUL; the known weights say that MUL costs 2 times ADD
    weights_by_key = {
        "a": FlopWeights(weights={FlopType.ADD: 1.0, FlopType.MUL: 2.0}),
        "b": FlopWeights(weights={FlopType.ADD: 4.0}),
    }

    # --- act --------------------------
    root = FlopWeightsTree.from_flat_dict("root", weights_by_key)

    # --- assert -----------------------
    assert root.weights.weights[FlopType.ADD] == pytest.approx(2.0)
    assert root.weights.weights[FlopType.MUL] == pytest.approx(4.0)  # the geometric mean of 2 and the imputed 8
    assert math.isnan(root.children[1].weights.weights[FlopType.MUL])
