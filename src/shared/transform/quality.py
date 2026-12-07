"""Small blocking quality checks reusable by pipeline-owned validation functions."""

from __future__ import annotations

from functools import reduce
from operator import or_
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pyspark.sql import DataFrame


def require_columns(frame: DataFrame, *columns: str) -> None:
    """Check that a DataFrame contains every required business column.

    Args:
        frame: DataFrame whose columns are checked.
        *columns: Required column names.

    Raises:
        ValueError: If one or more required columns are absent.
    """
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")


def require_non_null(frame: DataFrame, *columns: str) -> None:
    """Reject a DataFrame containing nulls in selected columns.

    Args:
        frame: DataFrame to validate.
        *columns: Non-empty set of columns that must be populated.

    Raises:
        ValueError: If no columns are supplied or any selected value is null.
    """
    from pyspark.sql import functions as F

    if not columns:
        raise ValueError("Non-null checks require at least one column.")
    require_columns(frame, *columns)
    invalid = reduce(or_, (F.col(column).isNull() for column in columns))
    if frame.filter(invalid).limit(1).count():
        raise ValueError(f"Null values are not allowed in {columns}.")


def require_unique(frame: DataFrame, *columns: str) -> None:
    """Require unique values for the supplied key columns.

    Args:
        frame: DataFrame to validate.
        *columns: Non-empty key whose values must be unique.

    Raises:
        ValueError: If no key columns are supplied or duplicate keys exist.
    """
    from pyspark.sql import functions as F

    if not columns:
        raise ValueError("Uniqueness checks require at least one column.")
    require_columns(frame, *columns)
    duplicates = frame.groupBy(*columns).agg(
        F.count(F.lit(1)).alias("__quality_row_count")
    )
    if duplicates.filter(F.col("__quality_row_count") > 1).limit(1).count():
        raise ValueError(f"Duplicate values are not allowed for key {columns}.")


def require_non_negative(frame: DataFrame, column: str) -> None:
    """Require numeric values in a column to be zero or greater.

    Args:
        frame: DataFrame to validate.
        column: Numeric column checked for negative values.

    Raises:
        ValueError: If the column is missing or contains a negative value.
    """
    from pyspark.sql import functions as F

    require_columns(frame, column)
    if frame.filter(F.col(column) < 0).limit(1).count():
        raise ValueError(f"Negative values are not allowed in {column}.")
