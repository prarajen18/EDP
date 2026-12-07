"""Typed contracts for registered, pipeline-owned transformations."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from shared.extract.models import TargetLocation

if TYPE_CHECKING:
    from pyspark.sql import DataFrame, SparkSession


@dataclass(frozen=True)
class TransformationOutput:
    """A named output resolved to a product table and optional external path."""

    namespace: str
    target: TargetLocation

    @property
    def table_name(self) -> str:
        """Build the quoted table name for this output.

        Returns:
            Fully qualified Unity Catalog table name.
        """
        return f"{self.namespace}.`{self.target.table_name}`"


@dataclass(frozen=True)
class TransformationHandler:
    """Pipeline-owned transform logic, generation, and blocking quality gates."""

    inputs: frozenset[str]
    outputs: frozenset[str]
    transform: Callable[[Mapping[str, DataFrame]], Mapping[str, DataFrame]]
    validate_inputs: Callable[[Mapping[str, DataFrame]], None]
    validate_outputs: Callable[[Mapping[str, DataFrame]], None]
    generate: Callable[[SparkSession], Mapping[str, DataFrame]] | None = None


@dataclass(frozen=True)
class TransformationConfiguration:
    """Resolved inputs, outputs, handler, and audit destination for a pipeline."""

    inputs: dict[str, str]
    outputs: dict[str, TransformationOutput]
    handler: TransformationHandler
    control_table: str
    control_table_path: str = ""
