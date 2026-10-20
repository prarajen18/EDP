
# ======================================================================
# Cell 3
# ======================================================================
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from delta.tables import DeltaTable
from pyspark.sql import SparkSession, functions as F

# ======================================================================
# Cell 4
# ======================================================================
%run gdp/ingestion_framework/util

# ======================================================================
# Cell 5
# ======================================================================
class LoadControlTable:
    CATALOG_TABLE_NAME = "load_control"

    SCHEMA = """
        source_name STRING,
        partition_name STRING,
        stage STRING,
        source_layout STRING,
        archive_path STRING,
        row_count LONG,
        batch_id STRING,
        status STRING,
        error_message STRING,
        started_at TIMESTAMP,
        completed_at TIMESTAMP
    """

    def __init__(
        self,
        spark: SparkSession,
        control_table_path: str,
        register_catalog_table: bool = False,
    ) -> None:
        """Store the Spark session/path and create the table if missing.

        Args:
            spark: Active Spark session.
            control_table_path: Path to the control Delta table.
            register_catalog_table: If True, registers this table at
                audit.load_control in the Spark metastore, for plain-SQL
                querying and Studio Data-pane visibility. Left False, stays
                path-only.
        """
        self._spark = spark
        self._path = control_table_path
        self._register_catalog_table = register_catalog_table
        self._ensure_table_exists()

    def _ensure_table_exists(self) -> None:
        """Create the control table at self._path if missing, and register
        it in the catalog (creating the database first if needed) if
        register_catalog_table was set.
        """
        if not DeltaTable.isDeltaTable(self._spark, self._path):
            empty_df = self._spark.createDataFrame([], self.SCHEMA)
            empty_df.write.format("delta").save(self._path)

        if self._register_catalog_table:
            self._spark.sql(f"CREATE DATABASE IF NOT EXISTS {AUDIT_CATALOG_SCHEMA}")
            self._spark.sql(
                f"CREATE TABLE IF NOT EXISTS {AUDIT_CATALOG_SCHEMA}.{self.CATALOG_TABLE_NAME} "
                f"USING DELTA LOCATION '{self._path}'"
            )

    def get_completed_partitions(self, source_name: str) -> set[str]:
        """Get partition names successfully processed for a source.

        Args:
            source_name: Source to look up.

        Returns:
            Partition names recorded as SUCCESS.
        """
        df = self._spark.read.format("delta").load(self._path)
        rows = (
            df.filter(
                (F.col("source_name") == source_name)
                & (F.col("stage") == Stage.BRONZE.value)
                & (F.col("status") == "SUCCESS")
            )
            .select("partition_name")
            .distinct()
            .collect()
        )
        return {r.partition_name for r in rows}

    def record_result(
        self,
        source_name: str,
        partition_name: str,
        source_layout: str,
        archive_path: str,
        row_count: int,
        batch_id: str,
        status: str,
        started_at: datetime,
        error_message: Optional[str] = None,
    ) -> None:
        """Append one result row to the control table.

        Args:
            source_name: Source this result belongs to.
            partition_name: Partition processed.
            source_layout: Detected layout for this run.
            archive_path: Archive path written to.
            row_count: Rows written to Bronze.
            batch_id: Identifier for this attempt.
            status: "SUCCESS" or "FAILED".
            started_at: When this attempt began.
            error_message: The exception's message on failure (str(exc),
                not a full traceback). None for a successful attempt.
        """
        record = [(
            source_name, partition_name, Stage.BRONZE.value, source_layout, archive_path,
            row_count, batch_id, status, error_message, started_at, datetime.now(timezone.utc),
        )]
        df = self._spark.createDataFrame(record, self.SCHEMA)
        df.write.format("delta").mode("append").save(self._path)
