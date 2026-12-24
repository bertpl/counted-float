"""This test pins where the warning of the deprecated `run_counted_float_benchmark` points."""

import warnings

from counted_float import benchmarking


def test_the_deprecation_warning_points_at_the_line_that_uses_the_alias(monkeypatch) -> None:
    # --- arrange ----------------------
    # the module stores the alias as an attribute at its first use and warns only then; deleting that
    # attribute makes it warn again, even if an earlier test used the alias
    monkeypatch.delitem(vars(benchmarking), "run_counted_float_benchmark", raising=False)

    # --- act --------------------------
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _ = benchmarking.run_counted_float_benchmark

    # --- assert -----------------------
    assert [(warning.category, warning.filename) for warning in caught] == [(DeprecationWarning, __file__)]
