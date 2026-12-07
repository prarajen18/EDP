"""Layer-independent pipeline progress in an external Unity Catalog Delta table."""

import logging
from datetime import datetime, timezone

from pyspark.sql import SparkSession, functions as F

from constants import (
    AuditColumn,
    DELTA_FORMAT,
    Layer,
    RunStatus,
    TargetType,
    WriteMode,
)
from shared.extract.models import TargetLocation
from shared.load import DeltaTableLoader


class LoadControlTable:
    SCHEMA = f"""
        {AuditColumn.PIPELINE_ID} STRING,
        {AuditColumn.SOURCE_NAME} STRING,
        {AuditColumn.PARTITION_NAME} STRING,
        {AuditColumn.STAGE} STRING,
        {AuditColumn.SOURCE_LAYOUT} STRING,
        {AuditColumn.ROW_COUNT} LONG,
        {AuditColumn.BATCH_ID} STRING,
        {AuditColumn.STATUS} STRING,
        {AuditColumn.ERROR_MESSAGE} STRING,
        {AuditColumn.STARTED_AT} TIMESTAMP,
        {AuditColumn.COMPLETED_AT} TIMESTAMP
    """

    def __init__(
        self,
        spark: SparkSession,
        table_name: str,
        storage_path: str,
        pipeline_id: str,
        layer: Layer,
        logger: logging.Logger,
    ) -> None:
        """Create or validate the external Delta table used for execution state.

        Args:
            spark: Active Spark session.
            table_name: Fully qualified Unity Catalog control-table name.
            storage_path: Configured external Delta location.
            pipeline_id: Pipeline whose state will be read and written.
            layer: Logical layer recorded for each outcome.
            logger: Logger shared with the Delta target validator.

        Raises:
            ValueError: If an existing table has a different type or location.
        """
        self._spark = spark
        self._table_name = table_name
        self._pipeline_id = pipeline_id
        self._layer = layer
        target = TargetLocation(
            table_type=TargetType.EXTERNAL, resolved_path=storage_path
        )
        DeltaTableLoader(spark, logger).validate_target(table_name, target)
        location = storage_path.replace("'", "''")
        spark.sql(
            f"CREATE TABLE IF NOT EXISTS {table_name} ({self.SCHEMA}) "
            f"USING DELTA LOCATION '{location}'"
        )

    def get_completed_partitions(self, source_name: str) -> set[str]:
        """Find successful partitions for this pipeline, layer, and dataset.

        Args:
            source_name: Dataset identifier stored in the audit records.

        Returns:
            Set of partition names already recorded as successful.
        """
        rows = (
            self._spark.table(self._table_name)
            .filter(
                (F.col(AuditColumn.PIPELINE_ID.value) == self._pipeline_id)
                & (F.col(AuditColumn.SOURCE_NAME.value) == source_name)
                & (F.col(AuditColumn.STAGE.value) == self._layer.name)
                & (F.col(AuditColumn.STATUS.value) == RunStatus.SUCCESS.value)
            )
            .select(AuditColumn.PARTITION_NAME.value)
            .distinct()
            .collect()
        )
        return {row[AuditColumn.PARTITION_NAME.value] for row in rows}

    def record_result(
        self,
        source_name: str,
        partition_name: str,
        source_layout: str,
        row_count: int,
        batch_id: str,
        status: str,
        started_at: datetime,
        error_message: str | None = None,
    ) -> None:
        """Append an extraction or transformation outcome to the audit table.

        Args:
            source_name: Dataset identifier, or `pipeline` for a run-level failure.
            partition_name: Source partition or synthetic partition for a batch.
            source_layout: Physical layout, configured layout before detection,
                or operation that produced the result.
            row_count: Number of output rows recorded for the attempt.
            batch_id: Stable identifier for this execution attempt.
            status: Success or failure status value.
            started_at: UTC time when processing began.
            error_message: Optional failure detail stored with the audit row.
        """
        record = [
            (
                self._pipeline_id,
                source_name,
                partition_name,
                self._layer.name,
                source_layout,
                row_count,
                batch_id,
                status,
                error_message,
                started_at,
                datetime.now(timezone.utc),
            )
        ]
        self._spark.createDataFrame(record, self.SCHEMA).write.format(
            DELTA_FORMAT
        ).mode(WriteMode.APPEND.value).saveAsTable(self._table_name)
