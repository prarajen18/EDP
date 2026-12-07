"""Validate orders before publishing the Silver snapshot."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from shared.transform.quality import (
    require_non_negative,
    require_non_null,
    require_unique,
)
from shared.transform.handlers import identity_transform, no_validation
from shared.transform.models import TransformationHandler

if TYPE_CHECKING:
    from pyspark.sql import DataFrame


def validate(inputs: Mapping[str, "DataFrame"]) -> None:
    """Validate the Silver order input before publication.

    Args:
        inputs: Named input frames containing `orders`.

    Raises:
        ValueError: If required values are null, IDs are duplicated, or amounts
            are negative.
    """
    orders = inputs["orders"]
    require_non_null(orders, "order_id", "user_id", "amount")
    require_unique(orders, "order_id")
    require_non_negative(orders, "amount")


HANDLER = TransformationHandler(
    inputs=frozenset({"orders"}),
    outputs=frozenset({"orders"}),
    transform=identity_transform,
    validate_inputs=validate,
    validate_outputs=no_validation,
)
