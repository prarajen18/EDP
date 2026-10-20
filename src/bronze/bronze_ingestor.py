
# ======================================================================
# Cell 2
# ======================================================================
from __future__ import annotations

from datetime import datetime
from typing import Optional
from urllib.parse import unquote

from delta.tables import DeltaTable
from pyspark.sql import DataFrame, SparkSession, functions as F

# ======================================================================
# Cell 3
# ======================================================================
%run gdp/ingestion_framework/util

# ======================================================================
# Cell 4
# ======================================================================
class BronzeIngestor:
    def __init__(self, spark: SparkSession, fs_helper: FileSystemHelper, logger) -> None:
        """Store the Spark session, filesystem helper and logger for use throughout this class.

        Args:
            spark: Active Spark session.
            fs_helper: Filesystem helper for listing/existence checks.
            logger: AdpLogger or compatible - needs .warning() and .error().
        """
        self._spark = spark
        self._fs = fs_helper
        self._logger = logger

    def discover_new_partitions(self, config: SourceConfig, already_done: set[str]) -> list[str]:
        """Find source partition folders not yet processed (dated sources only).

        Args:
            config: Source configuration.
            already_done: Partition names already recorded as successful.

        Returns:
            New partition folder names, ordered oldest to newest.
        """
        available = self._fs.list_subdirectories(config.source.resolved_path)
        candidates = [p for p in available if p.startswith(config.source.partition_pattern)]
        new_candidates = [c for c in candidates if c not in already_done]
        return self._sort_partitions(config, new_candidates)

    def get_latest_partition(self, config: SourceConfig, partition_names: list[str]) -> str:
        """Return the chronologically latest of the given partition names.

        Args:
            config: Source configuration.
            partition_names: Non-empty list of partition names to compare.

        Returns:
            The latest partition name.
        """
        return self._sort_partitions(config, partition_names)[-1]

    def _sort_partitions(self, config: SourceConfig, partition_names: list[str]) -> list[str]:
        """Order partition names oldest to newest.

        Uses config.source.partition_datetime_format to parse real datetimes when
        set, falling back to a plain string sort otherwise. A partition
        that fails to parse is logged and sorted first (oldest), rather
        than blocking the rest.

        See Confluence: [PLACEHOLDER - partition ordering].

        Args:
            config: Source configuration.
            partition_names: Partition names to order.

        Returns:
            Partition names, oldest to newest.
        """
        if not config.source.partition_datetime_format:
            return sorted(partition_names)

        def parse_key(partition_name: str):
            value = self._extract_partition_value(config, partition_name)
            try:
                return datetime.strptime(value, config.source.partition_datetime_format)
            except ValueError:
                self._logger.warning(
                    f"[{config.source_name}] Could not parse datetime from partition "
                    f"{partition_name!r} using format {config.source.partition_datetime_format!r} - "
                    f"sorting it first (oldest) as a safe fallback."
                )
                return datetime.min

        return sorted(partition_names, key=parse_key)

    @staticmethod
    def _extract_partition_value(config: SourceConfig, partition_name: str) -> str:
        """Extract and URL-decode the value portion of a partition name.

        Args:
            config: Source configuration.
            partition_name: Raw partition folder name.

        Returns:
            The decoded partition value.
        """
        return unquote(partition_name.removeprefix(config.source.partition_pattern))

    def ingest_partition(
        self, config: SourceConfig, partition_name: str, layout: SourceLayout, batch_id: str
    ) -> tuple[str, int]:
        """Read one partition, archive it, then write it into Bronze.

        Archive always happens first and unconditionally, before Bronze's
        schema-drift check can reject the data - so the DR copy exists even
        if the Bronze write later fails.

        See Confluence: [PLACEHOLDER - Bronze ingestion design].

        Args:
            config: Source configuration.
            partition_name: Partition to process.
            layout: How to read the source (see SourceLayout).
            batch_id: This attempt's identifier.

        Returns:
            (archive_path, row_count) for this run.
        """
        source_df = self._read_source(config, partition_name, layout)

        # Archive before Bronze's schema-drift check can reject anything -
        # see Confluence: [PLACEHOLDER - archive ordering requirement].
        archive_path = f"{config.archive.resolved_path.rstrip('/')}/{partition_name}/{batch_id}"
        self._write_sized(source_df, archive_path, config.target.target_file_size_mb)

        row_count = self._write_bronze(config, partition_name, source_df, batch_id)
        return archive_path, row_count

    def _read_source(self, config: SourceConfig, partition_name: str, layout: SourceLayout) -> DataFrame:
        """Read one partition's data per layout, or via watermark if set.

        Args:
            config: Source configuration.
            partition_name: Partition to read.
            layout: How to read the source.

        Returns:
            The source data.
        """
        if config.source.watermark_column:
            return self._read_source_by_watermark(config)

        load_dt_value = self._extract_partition_value(config, partition_name)

        if layout is SourceLayout.PER_PARTITION_DELTA:
            source_path = f"{config.source.resolved_path.rstrip('/')}/{partition_name}"
            return self._spark.read.format("delta").load(source_path)

        if layout is SourceLayout.ROOT_PARTITIONED_DELTA:
            return (
                self._spark.read.format("delta").load(config.source.resolved_path)
                .filter(F.col(config.source.partition_column) == load_dt_value)
            )

        if layout is SourceLayout.DATED_PLAIN_FILES:
            source_path = f"{config.source.resolved_path.rstrip('/')}/{partition_name}"
            return (
                self._spark.read.format(config.source.file_format)
                .option("recursiveFileLookup", "true")
                .load(source_path)
            )

        if layout is SourceLayout.FLAT_DELTA:
            return self._spark.read.format("delta").load(config.source.resolved_path)

        # FLAT_FILES
        return (
            self._spark.read.format(config.source.file_format)
            .option("recursiveFileLookup", "true")
            .load(config.source.resolved_path)
        )

    def _read_source_by_watermark(self, config: SourceConfig) -> DataFrame:
        """Read the source filtered to rows newer than Bronze's current
        watermark max.

        Only valid with layouts that have one queryable location
        (everything except PER_PARTITION_DELTA). config.target.is_full_load skips
        the filter and returns the whole table.

        See Confluence: [PLACEHOLDER - watermark-based reading].

        Args:
            config: Source configuration.

        Returns:
            The filtered (or, for a full load, unfiltered) source data.
        """
        # Delta layouts read via format("delta"); plain-file layouts need
        # config.source.file_format explicitly - Spark can't infer it.
        if config.source.expected_layout in (SourceLayout.FLAT_DELTA, SourceLayout.ROOT_PARTITIONED_DELTA):
            source_df = self._spark.read.format("delta").load(config.source.resolved_path)
        else:
            source_df = self._spark.read.format(config.source.file_format).load(config.source.resolved_path)

        if config.target.is_full_load:
            return source_df

        bronze_max = self._get_bronze_watermark_max(config)
        if bronze_max is not None:
            source_df = source_df.filter(F.col(config.source.watermark_column) > F.lit(bronze_max))
        return source_df

    def _get_bronze_watermark_max(self, config: SourceConfig):
        """Return Bronze's current MAX(watermark_column).

        Args:
            config: Source configuration.

        Returns:
            The max value, or None if Bronze doesn't exist yet or has no rows.
        """
        if not DeltaTable.isDeltaTable(self._spark, config.target.resolved_path):
            return None

        max_row = (
            self._spark.read.format("delta").load(config.target.resolved_path)
            .agg(F.max(config.source.watermark_column))
            .collect()[0]
        )
        return max_row[0]

    def _write_bronze(
        self, config: SourceConfig, partition_name: str, source_df: DataFrame, batch_id: str
    ) -> int:
        """Stamp audit columns, check schema drift, and write into Bronze.

        Full snapshot and full-load both wholesale-overwrite the whole
        table, no partitioning; is_full_load skips the schema-drift check.
        Incremental stays date-partitioned and replaces its own earlier
        attempt, so a retry does not create duplicates (see
        _append_incremental).

        See Confluence: [PLACEHOLDER - Bronze write strategy].

        Args:
            config: Source configuration.
            partition_name: Partition being written.
            source_df: Data read from source.
            batch_id: This attempt's identifier.

        Returns:
            Row count written.
        """
        load_dt_value = self._extract_partition_value(config, partition_name)
        bronze_df = self._add_audit_columns(config, source_df, load_dt_value, batch_id)
        bronze_df = self._coalesce_if_oversized(bronze_df, config.target.target_file_size_mb)

        if config.target.is_full_load or config.source.is_full_snapshot:
            self._overwrite_bronze(config, bronze_df)
        else:
            self._append_incremental(config, bronze_df, load_dt_value)

        if config.target.register_bronze_catalog_table:
            self._register_catalog_table(config)

        return self._row_count_from_last_write(config.target.resolved_path)

    @staticmethod
    def _add_audit_columns(
        config: SourceConfig, source_df: DataFrame, load_dt_value: str, batch_id: str
    ) -> DataFrame:
        """Add the columns every Bronze row carries (partition value, source, timestamp, batch).

        Args:
            config: Source configuration.
            source_df: Data read from source.
            load_dt_value: This run's partition value.
            batch_id: This attempt's identifier.

        Returns:
            The DataFrame with the audit columns added.
        """
        return (
            source_df
            .withColumn(config.source.partition_column, F.lit(load_dt_value))
            .withColumn("source_name", F.lit(config.source_name))
            .withColumn("ingestion_timestamp", F.current_timestamp())
            .withColumn("batch_id", F.lit(batch_id))
            .withColumn("is_full_snapshot", F.lit(config.source.is_full_snapshot))
        )

    def _overwrite_bronze(self, config: SourceConfig, bronze_df: DataFrame) -> None:
        """Full snapshot / full load: replace the whole Bronze table.

        Bronze then reflects only the most recent full picture. A full load
        skips the schema-drift check, because the schema is being replaced anyway.

        Args:
            config: Source configuration.
            bronze_df: Data to write, audit columns already added.
        """
        if (
            config.source.is_full_snapshot
            and not config.target.is_full_load
            and config.target.validate_schema_drift
        ):
            self._check_schema_drift(config, bronze_df)

        (
            bronze_df.write
            .format("delta")
            .mode("overwrite")
            .option("overwriteSchema", "true")
            .save(config.target.resolved_path)
        )

    def _append_incremental(
        self, config: SourceConfig, bronze_df: DataFrame, load_dt_value: str
    ) -> None:
        """Incremental: add this run's rows without touching other days.

        - Watermark sources: append the new rows. Several runs on one day each
          add different rows, and a retry is safe because the watermark filter
          skips rows already in Bronze.
        - Dated and flat sources: replace the whole partition value (this
          date), so a retry replaces its own earlier attempt and adds no
          duplicates.

        Args:
            config: Source configuration.
            bronze_df: Data to write, audit columns already added.
            load_dt_value: This run's partition value.
        """
        if config.target.validate_schema_drift:
            self._check_schema_drift(config, bronze_df)

        partition_col = config.source.partition_column
        writer = (
            bronze_df.write
            .format("delta")
            .partitionBy(partition_col)
            .option("mergeSchema", "true")
        )

        if config.source.watermark_column:
            writer = writer.mode("append")
        else:
            writer = writer.mode("overwrite").option(
                "replaceWhere", f"{partition_col} = '{load_dt_value}'"
            )

        writer.save(config.target.resolved_path)

    def _register_catalog_table(self, config: SourceConfig) -> None:
        """Make the Bronze table queryable by name as bronze.<source_name>.

        Args:
            config: Source configuration.
        """
        self._spark.sql(f"CREATE DATABASE IF NOT EXISTS {BRONZE_CATALOG_SCHEMA}")
        self._spark.sql(
            f"CREATE TABLE IF NOT EXISTS {BRONZE_CATALOG_SCHEMA}.{config.source_name} "
            f"USING DELTA LOCATION '{config.target.resolved_path}'"
        )

    def _check_schema_drift(self, config: SourceConfig, incoming_df: DataFrame) -> None:
        """Compare incoming schema against Bronze's current schema.

        Args:
            config: Source configuration.
            incoming_df: DataFrame about to be written to Bronze.

        Raises:
            RuntimeError: On dropped columns or changed data types.
        """
        if not DeltaTable.isDeltaTable(self._spark, config.target.resolved_path):
            return  # first-ever load - nothing to compare against yet

        existing_fields = {
            f.name.lower(): f.dataType
            for f in self._spark.read.format("delta").load(config.target.resolved_path).schema.fields
        }
        incoming_fields = {f.name.lower(): f.dataType for f in incoming_df.schema.fields}

        dropped_columns = existing_fields.keys() - incoming_fields.keys()
        type_changed_columns = {
            name for name in existing_fields.keys() & incoming_fields.keys()
            if existing_fields[name] != incoming_fields[name]
        }
        new_columns = incoming_fields.keys() - existing_fields.keys()

        if new_columns:
            self._logger.warning(
                f"[{config.source_name}] New column(s), added via mergeSchema: {sorted(new_columns)}"
            )

        if dropped_columns or type_changed_columns:
            raise RuntimeError(
                f"[{config.source_name}] Breaking schema change - dropped: "
                f"{sorted(dropped_columns) or 'none'}, type-changed: "
                f"{sorted(type_changed_columns) or 'none'}. Set "
                f"SourceConfig.target.validate_schema_drift=False to bypass if intentional."
            )

    def _row_count_from_last_write(self, bronze_path: str) -> int:
        """Read row count from the most recent Delta commit's metrics.

        Args:
            bronze_path: Path to the Bronze table.

        Returns:
            Row count written by the last commit.
        """
        delta_table = DeltaTable.forPath(self._spark, bronze_path)
        last_op_metrics = (
            delta_table.history(1).select("operationMetrics").collect()[0]["operationMetrics"]
        )
        return int(last_op_metrics.get("numOutputRows", 0))

    @staticmethod
    def _estimate_size_bytes(df: DataFrame) -> Optional[int]:
        """Estimate a DataFrame's size from Spark's query-plan statistics.

        Args:
            df: DataFrame to estimate.

        Returns:
            Estimated size in bytes, or None if unavailable/unreliable.
        """
        try:
            size = df._jdf.queryExecution().optimizedPlan().stats().sizeInBytes()
            if size <= 0 or size >= 9223372036854775807:  # Long.MAX_VALUE - stats unknown
                return None
            return size
        except Exception:
            return None

    @classmethod
    def _coalesce_if_oversized(cls, df: DataFrame, target_file_size_mb: int) -> DataFrame:
        """Coalesce down to a size-appropriate partition count if needed.

        Args:
            df: DataFrame to size.
            target_file_size_mb: Target size per output file.

        Returns:
            The DataFrame, coalesced if it was oversized.
        """
        size_bytes = cls._estimate_size_bytes(df)
        if size_bytes is not None:
            target_bytes = target_file_size_mb * 1024 * 1024
            target_partitions = max(1, -(-size_bytes // target_bytes))  # ceiling division
            if df.rdd.getNumPartitions() > target_partitions:
                return df.coalesce(target_partitions)
        return df

    @classmethod
    def _write_sized(cls, df: DataFrame, target_path: str, target_file_size_mb: int) -> None:
        """Write a DataFrame as Delta, coalescing first if oversized.

        Args:
            df: Data to write.
            target_path: Destination path.
            target_file_size_mb: Target size per output file.
        """
        df = cls._coalesce_if_oversized(df, target_file_size_mb)
        df.write.format("delta").mode("overwrite").save(target_path)
