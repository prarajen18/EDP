"""Aggregate orders by customer."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from shared.transform.handlers import no_validation
from shared.transform.models import TransformationHandler

from shared.transform.quality import require_non_null, require_unique

if TYPE_CHECKING:
    from pyspark.sql import DataFrame


def validate_inputs(inputs: Mapping[str, "DataFrame"]) -> None:
    """Validate Gold inputs and ensure every order references a known user.

    Args:
        inputs: Named `orders` and `users` input DataFrames.

    Raises:
        ValueError: If required values are missing, keys are duplicated, or an
            order has no matching user.
    """
    orders, users = inputs["orders"], inputs["users"]
    require_non_null(orders, "order_id", "user_id", "amount")
    require_non_null(users, "user_id", "user_name")
    require_unique(orders, "order_id")
    require_unique(users, "user_id")
    if orders.join(users.select("user_id"), "user_id", "left_anti").limit(1).count():
        raise ValueError("Orders must reference an existing user.")


def transform(inputs: Mapping[str, "DataFrame"]) -> dict[str, "DataFrame"]:
    """Aggregate order counts and amounts by user.

    Args:
        inputs: Validated `orders` and `users` DataFrames.

    Returns:
        Mapping containing the `customer_orders` aggregate DataFrame.
    """
    from pyspark.sql import functions as F

    orders, users = inputs["orders"], inputs["users"]
    joined = orders.join(users, "user_id", "inner")
    return {
        "customer_orders": joined.groupBy("user_id", "user_name").agg(
            F.count("order_id").alias("order_count"),
            F.sum("amount").alias("total_amount"),
        )
    }


HANDLER = TransformationHandler(
    inputs=frozenset({"orders", "users"}),
    outputs=frozenset({"customer_orders"}),
    transform=transform,
    validate_inputs=validate_inputs,
    validate_outputs=no_validation,
)
