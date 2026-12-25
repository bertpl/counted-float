"""This module estimates the missing values of a matrix from the other values.

Each row and each column gets a factor, and the estimate of a value is the product of its 2 factors. The
factors are fitted to the known values in steps. Each step multiplies the factors by corrections, until all
corrections are almost 1.
"""

import math
import sys
import warnings

from .geo_mean import geo_mean

# `impute_missing_data` stops after this number of steps, and then issues a warning. That only happens when
# few rows and columns have known values in common.
_MAX_ITER = 250


def _reachable_tolerance(n_rows: int, n_cols: int) -> float:
    """Return how close to 1 all corrections can get despite rounding errors.

    A correction is the geometric mean over the known values of 1 row or column, so its rounding error grows
    with the size of the matrix. A constant tolerance would be too large for a small matrix, or out of reach
    for a large one.
    """
    return max(n_rows, n_cols) * sys.float_info.epsilon


def _axis_corrections(matrix: list[list[float]], own: list[float], other: list[float]) -> list[float]:
    """Return for each row the number by which its factor has to be multiplied.

    The estimate of an entry is the factor of its row times the factor of its column. The correction of a row
    is the geometric mean of the ratios between its known entries and their estimates.

    With this correction, the row fits as well as possible while the column factors stay the same: the sum of
    the squared differences of the logarithms is as small as it can be.

    Pass the transposed matrix, and swap the 2 lists of factors, to get the corrections of the columns.

    Args:
        matrix: The matrix, with NaN for each missing value.
        own: The factors of the rows.
        other: The factors of the columns.

    Returns:
        A correction per row, which is NaN for a row that has no known entry to compare with.
    """
    corrections: list[float] = []
    for i, row in enumerate(matrix):
        own_is_missing = math.isnan(own[i])
        factors = [
            value / (own[i] * other[j])
            for j, value in enumerate(row)
            if not (own_is_missing or math.isnan(value) or math.isnan(other[j]))
        ]
        if factors:
            corrections.append(geo_mean(factors))
        else:
            corrections.append(math.nan)
    return corrections


def impute_missing_data(data: list[list[float]]) -> list[list[float]]:
    """Return a copy of a matrix in which missing values are estimated from the others.

    Each row and each column gets a factor, chosen so that the product of the 2 factors is as close as
    possible to each known value. A missing value then becomes the product of its 2 factors.

    - A missing value stays missing if its row or its column has no known value.
    - If the known values form groups that share no row and no column, the factors of 1 group are unrelated to
      those of another. An estimate in the row of 1 group and the column of another is then meaningless.

    Args:
        data: The matrix as a list of rows, with NaN for each missing value. All other values must be
            finite and positive.

    Returns:
        A new matrix; `data` is not changed.

    Raises:
        ValueError: If a value is 0, negative or infinite.
    """
    # --- check the known values -----------------
    # The factors computed below are finite and positive, so the product of 2 factors can't equal a known
    # value that is 0, negative or infinite.
    for row in data:
        for value in row:
            if not (math.isnan(value) or (math.isfinite(value) and value > 0)):
                raise ValueError(
                    f"missing values cannot be estimated, because a known value is 0, negative or infinite: {value}"
                )

    # --- rank-1 approx --------------------------
    # c_rows and c_cols are the factors of the rows and the columns. Their product approximates the matrix:
    # `data[i][j]` is about `c_rows[i] * c_cols[j]`.
    n_rows, n_cols = len(data), len(data[0])
    c_rows, c_cols = [1.0] * n_rows, [1.0] * n_cols

    # `data` doesn't change, so it is transposed only once
    transposed = [list(column) for column in zip(*data, strict=True)]
    tolerance = _reachable_tolerance(n_rows, n_cols)

    for _i in range(_MAX_ITER):
        # Each step fits the row factors to the current column factors, and then the column factors to the new
        # row factors. Both computations are exact, so the result improves with every step.
        #
        # The column corrections need the new row factors. Suppose that all estimates are too small by the
        # same factor: computing both corrections from the old factors would apply that factor twice, and the
        # estimates would become too large.
        c_row_correct = _axis_corrections(data, c_rows, c_cols)
        c_rows = [c * correction for c, correction in zip(c_rows, c_row_correct, strict=True)]
        c_col_correct = _axis_corrections(transposed, c_cols, c_rows)
        c_cols = [c * correction for c, correction in zip(c_cols, c_col_correct, strict=True)]

        # The fit is done when all corrections are almost 1.0. A row or column without known values has a NaN
        # correction, which doesn't count here.
        finite = [c for c in (c_row_correct + c_col_correct) if not math.isnan(c)]
        if not finite:
            # the matrix has no known values, so there is nothing to fit
            break
        if max(abs(c - 1.0) for c in finite) < tolerance:
            break
    else:
        warnings.warn(
            f"rank-1 imputation did not reach tolerance {tolerance:g} within {_MAX_ITER} sweeps; "
            f"imputed values may be inaccurate. This indicates an extremely weakly-connected "
            f"pattern of observed cells.",
            RuntimeWarning,
            stacklevel=2,
        )

    # --- fill missing data ----------------------
    result = [row[:] for row in data]
    for i_row in range(n_rows):
        for i_col in range(n_cols):
            if math.isnan(result[i_row][i_col]) and not (math.isnan(c_rows[i_row]) or math.isnan(c_cols[i_col])):
                result[i_row][i_col] = c_rows[i_row] * c_cols[i_col]

    return result
