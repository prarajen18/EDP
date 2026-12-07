"""Extract source data and delegate Delta target loading."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from urllib.parse import unquote

from delta.tables import DeltaTable
from pyspark.sql import DataFrame, SparkSession, functions as F

from constants import (
    DELTA_FORMAT,
    MAX_RECORDS_PER_FILE_OPTION,
    RECURSIVE_FILE_LOOKUP_OPTION,
    SPARK_TIMESTAMP_TYPE,
    AuditColumn,
    WriteMode,
)
from runtime import RunParameters
from shared.load import DeltaTableLoader

from .filesystem import FileSystemHelper
from .models import DatasetConfig, SourceLayout


class DatasetExtractor:
    def __init__(
        self, spark: SparkSession, fs_helper: FileSystemHelper, logger: logging.Logger
    ) -> None:
        """Store the Spark session, filesystem helper and logger for use throughout this class.

        Args:
            spark: Active Spark session.
            fs_helper: Filesystem helper for listing/existence checks.
            logger: Logger for extraction errors and schema diagnostics.
        """
        self._spark = spark
        self._fs = fs_helper
        self._logger = logger
        self._loader = DeltaTableLoader(spark, logger)

    def discover_new_partitions(
        self, config: DatasetConfig, already_done: set[str]
    ) -> list[str]:
        """Find source partition folders not yet processed (dated sources only).

        Args:
            config: Source configuration.
            already_done: Partition names already recorded as successful.

        Returns:
            New partition folder names, ordered oldest to newest.
        """
        available = self._fs.list_subdirectories(config.source.resolved_path)
        candidates = [
            p for p in available if p.startswith(config.source.partition_pattern)
        ]
        new_candidates = [c for c in candidates if c not in already_done]
        return self._sort_partitions(config, new_candidates)

    def get_latest_partition(
        self, config: DatasetConfig, partition_names: list[str]
    ) -> str:
        """Return the chronologically latest of the given partition names.

        Args:
            config: Source configuration.
            partition_names: Non-empty list of partition names to compare.

        Returns:
            The latest partition name.
        """
        return self._sort_partitions(config, partition_names)[-1]

    def _sort_partitions(
        self, config: DatasetConfig, partition_names: list[str]
    ) -> list[str]:
        """Order partition names oldest to newest.

        Uses config.source.partition_datetime_format to parse real datetimes when
        set, using a plain string sort for ISO-date partition values otherwise.
        Invalid datetime values fail rather than silently changing execution order.

        Args:
            config: Source configuration.
            partition_names: Partition names to order.

        Returns:
            Partition names, oldest to newest.
        """
        if not config.source.partition_datetime_format:
            return sorted(partition_names)

        def parse_key(partition_name: str) -> datetime:
            """Parse a partition value as a datetime for chronological sorting.

            Args:
                partition_name: Folder name containing the encoded partition value.

            Returns:
                Parsed partition timestamp, normalized to UTC when naive.
            """
            value = self._extract_partition_value(config, partition_name)
            parsed = datetime.strptime(value, config.source.partition_datetime_format)
            return (
                parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
            )

        return sorted(partition_names, key=parse_key)

    @staticmethod
    def _extract_partition_value(config: DatasetConfig, partition_name: str) -> str:
        """Extract and URL-decode the value portion of a partition name.

        Args:
            config: Source configuration.
            partition_name: Raw partition folder name.

        Returns:
            The decoded partition value.
        """
        return unquote(partition_name.removeprefix(config.source.partition_pattern))

    def extract_partition(
        self,
        config: DatasetConfig,
        partition_name: str,
        layout: SourceLayout,
        parameters: RunParameters,
    ) -> int:
        """Read the source for this attempt and write one target partition.

        Args:
            config: Source configuration.
            partition_name: Partition to process.
            layout: How to read the source (see SourceLayout).
            parameters: Execution window and stable retry identifier.

        Returns:
            Number of rows written in this attempt.
        """
        self._validate_target(config)
        source_df = self._read_source(config, partition_name, layout, parameters)
        return self._write_dataset(
            config, partition_name, source_df, parameters.batch_id
        )

    def _read_source(
        self,
        config: DatasetConfig,
        partition_name: str,
        layout: SourceLayout,
        parameters: RunParameters,
    ) -> DataFrame:
        """Read one partition's data per layout, or via watermark if set.

        Args:
            config: Source configuration.
            partition_name: Partition to read.
            layout: How to read the source.
            parameters: Execution window and stable retry identifier.

        Returns:
            The source data.
        """
        if config.source.watermark_column:
            return self._read_source_by_watermark(config, parameters)
        if layout is SourceLayout.TABLE_DELTA:
            return DeltaTable.forName(self._spark, config.source.table_name).toDF()

        load_dt_value = self._extract_partition_value(config, partition_name)

        if layout is SourceLayout.PER_PARTITION_DELTA:
            source_path = f"{config.source.resolved_path.rstrip('/')}/{partition_name}"
            return self._read_files(config, source_path, DELTA_FORMAT)

        if layout is SourceLayout.ROOT_PARTITIONED_DELTA:
            return self._read_files(
                config, config.source.resolved_path, DELTA_FORMAT
            ).filter(F.col(config.source.partition_column) == load_dt_value)

        if layout is SourceLayout.DATED_PLAIN_FILES:
            source_path = f"{config.source.resolved_path.rstrip('/')}/{partition_name}"
            return self._read_files(
                config, source_path, config.source.file_format, recursive=True
            )

        if layout is SourceLayout.FLAT_DELTA:
            return self._read_files(config, config.source.resolved_path, DELTA_FORMAT)

        # FLAT_FILES
        return self._read_files(
            config,
            config.source.resolved_path,
            config.source.file_format,
            recursive=True,
        )

    def _read_files(
        self,
        config: DatasetConfig,
        path: str,
        file_format: str,
        recursive: bool = False,
    ) -> DataFrame:
        """Read a file location using its configured format and reader options.

        Args:
            config: Source settings containing schema and reader options.
            path: File or Delta location to load.
            file_format: Spark data source format.
            recursive: Whether to enable recursive file lookup.

        Returns:
            DataFrame loaded from the requested location.
        """
        reader = self._spark.read.format(file_format)
        if config.source.read_options:
            reader = reader.options(**config.source.read_options)
        if config.source.read_schema:
            reader = reader.schema(config.source.read_schema)
        if recursive:
            reader = reader.option(RECURSIVE_FILE_LOOKUP_OPTION, "true")
        return reader.load(path)

    def _read_source_by_watermark(
        self, config: DatasetConfig, parameters: RunParameters
    ) -> DataFrame:
        """Read the source filtered to rows newer than the target's current
        watermark max.

        Only valid with one queryable source location. Apply the half-open
        execution window before excluding already extracted watermark values.

        Args:
            config: Source configuration.
            parameters: Half-open execution window and retry identifier.

        Returns:
            The window-bounded, watermark-filtered source data.
        """
        # Delta layouts read via format("delta"); plain-file layouts need
        # config.source.file_format explicitly - Spark can't infer it.
        if config.source.table_name:
            source_df = DeltaTable.forName(self._spark, config.source.table_name).toDF()
        elif config.source.expected_layout in (
            SourceLayout.FLAT_DELTA,
            SourceLayout.ROOT_PARTITIONED_DELTA,
        ):
            source_df = self._read_files(
                config, config.source.resolved_path, DELTA_FORMAT
            )
        else:
            source_df = self._read_files(
                config, config.source.resolved_path, config.source.file_format
            )

        watermark = F.col(config.source.watermark_column).cast(SPARK_TIMESTAMP_TYPE)
        source_df = source_df.filter(
            (watermark >= F.lit(parameters.window_start))
            & (watermark < F.lit(parameters.window_end))
        )
        return self._exclude_loaded_watermarks(config, source_df)

    def _exclude_loaded_watermarks(
        self, config: DatasetConfig, source_df: DataFrame
    ) -> DataFrame:
        """Remove watermark rows already represented in the target table.

        Args:
            config: Source and target settings, including the watermark column.
            source_df: Window-bounded source DataFrame.

        Returns:
            Source rows whose watermark exceeds the target's current maximum.
        """
        target_max = self._get_target_watermark_max(config)
        if target_max is not None:
            watermark = F.col(config.source.watermark_column).cast(SPARK_TIMESTAMP_TYPE)
            source_df = source_df.filter(
                watermark > F.lit(target_max).cast(SPARK_TIMESTAMP_TYPE)
            )
        return source_df

    def _get_target_watermark_max(self, config: DatasetConfig) -> datetime | None:
        """Return the target's current MAX(watermark_column).

        Args:
            config: Source configuration.

        Returns:
            The max value, or None if the target doesn't exist yet or has no rows.
        """
        if not self._spark.catalog.tableExists(config.table_name):
            return None

        max_row = (
            self._spark.table(config.table_name)
            .agg(
                F.max(F.col(config.source.watermark_column).cast(SPARK_TIMESTAMP_TYPE))
            )
            .collect()[0]
        )
        value = max_row[0]
        if value is not None and not isinstance(value, datetime):
            raise TypeError("Spark returned a non-timestamp watermark maximum.")
        return value

    def _write_dataset(
        self,
        config: DatasetConfig,
        partition_name: str,
        source_df: DataFrame,
        batch_id: str,
    ) -> int:
        """Stamp audit columns, check schema drift, and write the target table.

        Full snapshot and full-load both wholesale-overwrite the whole
        table, no partitioning; is_full_load skips the schema-drift check.
        Incremental stays date-partitioned and replaces its own earlier
        attempt, so a retry does not create duplicates (see
        _append_incremental).

        Args:
            config: Source configuration.
            partition_name: Partition being written.
            source_df: Data read from source.
            batch_id: This attempt's identifier.

        Returns:
            Row count written.
        """
        load_dt_value = self._extract_partition_value(config, partition_name)
        target_df = self._add_audit_columns(config, source_df, load_dt_value, batch_id)

        if config.target.is_full_load or config.source.is_full_snapshot:
            self._overwrite_target(config, target_df)
        else:
            self._append_incremental(config, target_df, load_dt_value)

        return self._row_count_from_last_write(config.table_name)

    @staticmethod
    def _add_audit_columns(
        config: DatasetConfig, source_df: DataFrame, load_dt_value: str, batch_id: str
    ) -> DataFrame:
        """Add the shared partition, source, timestamp, and batch audit columns.

        Args:
            config: Source configuration.
            source_df: Data read from source.
            load_dt_value: This run's partition value.
            batch_id: This attempt's identifier.

        Returns:
            The DataFrame with the audit columns added.
        """
        return (
            source_df.withColumn(config.source.partition_column, F.lit(load_dt_value))
            .withColumn(AuditColumn.PIPELINE_ID.value, F.lit(config.pipeline_id))
            .withColumn(AuditColumn.SOURCE_NAME.value, F.lit(config.source_name))
            .withColumn(AuditColumn.EXTRACT_TIMESTAMP.value, F.current_timestamp())
            .withColumn(AuditColumn.BATCH_ID.value, F.lit(batch_id))
            .withColumn(
                AuditColumn.IS_FULL_SNAPSHOT.value,
                F.lit(config.source.is_full_snapshot),
            )
        )

    def _overwrite_target(self, config: DatasetConfig, target_df: DataFrame) -> None:
        """Full snapshot / full load: replace the whole target table.

        The target then reflects only the most recent full picture. A full load
        skips the schema-drift check, because the schema is being replaced anyway.

        Args:
            config: Source configuration.
            target_df: Data to write, audit columns already added.
        """
        if (
            config.source.is_full_snapshot
            and not config.target.is_full_load
            and config.target.validate_schema_drift
        ):
            self._check_schema_drift(config, target_df)

        self._loader.overwrite(config.table_name, config.target, target_df)

    def _append_incremental(
        self, config: DatasetConfig, target_df: DataFrame, load_dt_value: str
    ) -> None:
        """Incremental: add this run's rows without touching other days.

        - Watermark sources: append the new rows. Several runs on one day each
          add different rows, and a retry is safe because the watermark filter
          skips rows already in the target.
        - Dated and flat sources: replace the whole partition value (this
          date), so a retry replaces its own earlier attempt and adds no
          duplicates.

        Args:
            config: Source configuration.
            target_df: Data to write, audit columns already added.
            load_dt_value: This run's partition value.
        """
        if config.target.validate_schema_drift:
            self._check_schema_drift(config, target_df)

        partition_col = config.source.partition_column
        writer = (
            target_df.write.format(DELTA_FORMAT)
            .partitionBy(partition_col)
            .option("mergeSchema", "true")
            .option(MAX_RECORDS_PER_FILE_OPTION, config.target.max_records_per_file)
        )

        if config.source.watermark_column:
            writer = writer.mode(WriteMode.APPEND.value)
        else:
            predicate_value = load_dt_value.replace("'", "''")
            writer = writer.mode(WriteMode.OVERWRITE.value).option(
                "replaceWhere",
                f"`{partition_col}` = '{predicate_value}'",
            )

        self._load_table(config, writer)

    def _validate_target(self, config: DatasetConfig) -> None:
        """Verify the existing table type and location against the dataset target.

        Args:
            config: Resolved dataset whose target must be checked.

        Raises:
            ValueError: If an existing target has a different type or location.
        """
        self._loader.validate_target(config.table_name, config.target)

    @staticmethod
    def _load_table(config: DatasetConfig, writer) -> None:
        """Save a DataFrame writer to the dataset's managed or external table.

        Args:
            config: Dataset containing the fully qualified target and location.
            writer: Configured Spark DataFrame writer.
        """
        DeltaTableLoader.load_table(config.table_name, config.target, writer)

    def _check_schema_drift(
        self, config: DatasetConfig, incoming_df: DataFrame
    ) -> None:
        """Compare incoming schema against the target's current schema.

        Args:
            config: Source configuration.
            incoming_df: DataFrame about to be written to the target.

        Raises:
            RuntimeError: On dropped columns or changed data types.
        """
        self._loader.validate_schema(config.table_name, incoming_df)

    def _row_count_from_last_write(self, table_name: str) -> int:
        """Read row count from the most recent Delta commit's metrics.

        Args:
            table_name: Fully qualified target table name.

        Returns:
            Row count written by the last commit.
        """
        delta_table = DeltaTable.forName(self._spark, table_name)
        last_op_metrics = (
            delta_table.history(1)
            .select("operationMetrics")
            .collect()[0]["operationMetrics"]
        )
        return int(last_op_metrics["numOutputRows"])
