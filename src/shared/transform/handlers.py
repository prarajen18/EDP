"""Resolve pipeline-owned transformation contracts without JSON-selected imports."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from constants import Layer
from shared.transform.models import TransformationHandler

if TYPE_CHECKING:
    from pyspark.sql import DataFrame


def identity_transform(
    frames: Mapping[str, "DataFrame"],
) -> Mapping[str, "DataFrame"]:
    """Pass generated named frames through unchanged.

    Args:
        frames: Named DataFrames produced by a pipeline generator.

    Returns:
        The same mapping of output names to DataFrames.
    """
    return frames


def no_validation(frames: Mapping[str, "DataFrame"]) -> None:
    """Accept frames when a pipeline stage has no additional quality checks.

    Args:
        frames: Named input or output DataFrames supplied to a handler stage.
    """


def get_transformation_handler(
    pipeline: str, layer: Layer, pipeline_folder: str
) -> TransformationHandler:
    """Load a handler from an explicitly registered transformation module.

    Args:
        pipeline: Registered pipeline identifier used in error messages.
        layer: Layer of the registered pipeline definition.
        pipeline_folder: Folder containing the registered pipeline definition.

    Returns:
        The module's validated `HANDLER` contract.

    Raises:
        ValueError: If the pipeline folder is unregistered or its handler is invalid.
    """
    match (layer, pipeline_folder):
        case (Layer.BRONZE, "example_order"):
            from pipelines.bronze.example_order import transformation as bronze_order

            module = bronze_order
        case (Layer.BRONZE, "example_user"):
            from pipelines.bronze.example_user import transformation as bronze_user

            module = bronze_user
        case (Layer.SILVER, "example_order"):
            from pipelines.silver.example_order import transformation as silver_order

            module = silver_order
        case (Layer.SILVER, "example_user"):
            from pipelines.silver.example_user import transformation as silver_user

            module = silver_user
        case (Layer.GOLD, "example_customer_orders"):
            from pipelines.gold.example_customer_orders import transformation as gold

            module = gold
        case _:
            raise ValueError(
                f"No transformation handler registered for pipeline: {pipeline} "
                f"({layer.value}/{pipeline_folder})"
            )
    handler = getattr(module, "HANDLER", None)
    if not isinstance(handler, TransformationHandler):
        raise ValueError(
            f"No valid transformation handler found for pipeline: {pipeline}"
        )
    return handler
