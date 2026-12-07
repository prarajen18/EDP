"""Shared Delta target validation and loading for extraction and transformations."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from delta.tables import DeltaTable
from pyspark.sql import DataFrame, SparkSession

from constants import DELTA_FORMAT, MAX_RECORDS_PER_FILE_OPTION, TargetType, WriteMode
from shared.extract.models import TargetLocation

if TYPE_CHECKING:
    from pyspark.sql.readwriter import DataFrameWriter


class DeltaTableLoader:
    """Validate Delta targets and load DataFrames into managed/external tables."""

    def __init__(self, spark: SparkSession, logger: logging.Logger) -> None:
        """Store the Spark session and logger used for shared target operations.

        Args:
            spark: Active Spark session for table metadata and writes.
            logger: Logger for schema-evolution diagnostics.
        """
        self._spark = spark
        self._logger = logger

    def validate_target(self, table_name: str, target: TargetLocation) -> None:
        """Ensure an existing target matches its configured type and location.

        Args:
            table_name: Fully qualified target table name.
            target: Expected managed/external type and resolved storage path.

        Raises:
            ValueError: If an existing table has a different type or location.
        """
        if self._spark.catalog.tableExists(table_name):
            metadata = self._spark.catalog.getTable(table_name)
            if metadata.tableType != target.table_type.value.upper():
                raise ValueError(
                    f"Existing target {table_name} has a different managed/external type."
                )
            table = DeltaTable.forName(self._spark, table_name)
            if target.table_type is TargetType.EXTERNAL:
                location = table.detail().select("location").first()["location"]
                if location.rstrip("/") != target.resolved_path.rstrip("/"):
                    raise ValueError(
                        f"Existing external target {table_name} has a different storage location."
                    )

    def validate_schema(self, table_name: str, incoming: DataFrame) -> None:
        """Check schema compatibility while allowing additive column changes.

        Args:
            table_name: Existing target table to compare.
            incoming: DataFrame schema proposed for writing.

        Raises:
            RuntimeError: If a column is dropped or an existing type changes.
        """
        if not self._spark.catalog.tableExists(table_name):
            return
        existing_fields = {
            field.name.lower(): field.dataType
            for field in self._spark.table(table_name).schema.fields
        }
        incoming_fields = {
            field.name.lower(): field.dataType for field in incoming.schema.fields
        }
        dropped = existing_fields.keys() - incoming_fields.keys()
        changed = {
            name
            for name in existing_fields.keys() & incoming_fields.keys()
            if existing_fields[name] != incoming_fields[name]
        }
        added = incoming_fields.keys() - existing_fields.keys()
        if added:
            self._logger.warning("New column(s) in %s: %s", table_name, sorted(added))
        if dropped or changed:
            raise RuntimeError(
                f"[{table_name}] Breaking schema change - dropped: "
                f"{sorted(dropped) or 'none'}, type-changed: "
                f"{sorted(changed) or 'none'}. Review the schema migration or "
                "explicitly disable validate_schema_drift."
            )

    @staticmethod
    def load_table(
        table_name: str, target: TargetLocation, writer: DataFrameWriter
    ) -> None:
        """Save a configured Delta target, adding its path for external tables.

        Args:
            table_name: Fully qualified Unity Catalog target table.
            target: Target type, location, and file-sizing settings.
            writer: Configured Spark DataFrame writer.
        """
        if target.table_type is TargetType.EXTERNAL:
            writer = writer.option("path", target.resolved_path)
        writer.option(
            "delta.targetFileSize", target.target_file_size_mb * 1024 * 1024
        ).saveAsTable(table_name)

    def overwrite(
        self, table_name: str, target: TargetLocation, frame: DataFrame
    ) -> None:
        """Overwrite one target after callers complete all publication gates.

        Args:
            table_name: Fully qualified output table.
            target: Resolved target type, location, and write settings.
            frame: Validated DataFrame to publish.
        """
        writer = (
            frame.write.format(DELTA_FORMAT)
            .mode(WriteMode.OVERWRITE.value)
            .option("overwriteSchema", "true")
            .option(MAX_RECORDS_PER_FILE_OPTION, target.max_records_per_file)
        )
        self.load_table(table_name, target, writer)
