"""This test pins where the warning of the deprecated `run_counted_float_benchmark` points."""

import warnings

from counted_float import benchmarking


def test_the_deprecation_warning_points_at_the_line_that_uses_the_alias(monkeypatch) -> None:
    # --- arrange ----------------------
    # the module binds the alias at its first use and then warns no more, so an earlier binding has to go
    monkeypatch.delitem(vars(benchmarking), "run_counted_float_benchmark", raising=False)

    # --- act --------------------------
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _ = benchmarking.run_counted_float_benchmark

    # --- assert -----------------------
    assert [(warning.category, warning.filename) for warning in caught] == [(DeprecationWarning, __file__)]
