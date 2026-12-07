"""Validate users before publishing the Silver snapshot."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from shared.transform.handlers import identity_transform, no_validation
from shared.transform.models import TransformationHandler
from shared.transform.quality import require_non_null, require_unique

if TYPE_CHECKING:
    from pyspark.sql import DataFrame


def validate(inputs: Mapping[str, "DataFrame"]) -> None:
    """Validate the Silver user input before publication.

    Args:
        inputs: Named input frames containing `users`.

    Raises:
        ValueError: If required values are null or user IDs are duplicated.
    """
    users = inputs["users"]
    require_non_null(users, "user_id", "user_name")
    require_unique(users, "user_id")


HANDLER = TransformationHandler(
    inputs=frozenset({"users"}),
    outputs=frozenset({"users"}),
    transform=identity_transform,
    validate_inputs=validate,
    validate_outputs=no_validation,
)
