
# ======================================================================
# Cell 2
# ======================================================================
    %run library/StorageConnector

# ======================================================================
# Cell 3
# ======================================================================
    %run gdp/ingestion_framework/util

# ======================================================================
# Cell 4
# ======================================================================
    %run gdp/ingestion_framework/bronze_ingestor

# ======================================================================
# Cell 5
# ======================================================================
    %run gdp/ingestion_framework/control_table

# ======================================================================
# Cell 6
# ======================================================================
    %run gdp/ingestion_framework/orchestrator

# ======================================================================
# Cell 7
# ======================================================================
"""
Driver notebook - single source, invoked by the Synapse Pipeline Notebook
Activity.

See Confluence: [PLACEHOLDER - driver notebook / %run setup] for the full
notebook-splitting instructions and the .whl migration path.
"""

from __future__ import annotations

from adp_package import AdpLogger
from pyspark.sql import SparkSession

try:
    from ingestion_framework import (
        AUDIT_CATALOG_SCHEMA,
        BronzeIngestionOrchestrator,
        BronzeIngestor,
        ConfigValidationError,
        LoadControlTable,
        MsSparkUtilsFileSystemHelper,
        PathResolver,
        SourceLayoutDetector,
        StorageLocation,
        build_source_config,
        load_config_dict,
        validate_source_config,
    )
except ImportError:
    pass  # classes already in the notebook's global scope via %run

# ======================================================================
# Cell 9
# ======================================================================
_CONTROL_TABLE_STORAGE_PATH = f"{AUDIT_CATALOG_SCHEMA}/{LoadControlTable.CATALOG_TABLE_NAME}"

# ======================================================================
# Cell 11
# ======================================================================
run_date: str = ""              # required for flat-layout sources; ignored for dated ones
source_config: str = ""        # JSON text - see the README config cheat-sheet

# ======================================================================
# Cell 13
# ======================================================================
if __name__ == "__main__":
    spark = SparkSession.builder.getOrCreate()

    # source_name is validated BEFORE AdpLogger is constructed - not after,
    # and not with a placeholder-name fallback. A logger built with a
    # generic "ingestion_framework" name is unfilterable in Splunk across a
    # broken run, so a missing/empty source_name fails here, loudly, before
    # any logger (or anything else) gets created at all.
    config_dict = load_config_dict(source_config)
    source_name = (config_dict.get("source_name") or "").strip()
    if not source_name:
        raise ValueError(
            "source_config.source_name must not be empty"
        )

    logger = AdpLogger(
        prefix="ingestion_framework", name=source_name, spark=spark, use_splunk_log=True
    )

    resolver = PathResolver(logger)

    config = build_source_config(config_dict, resolver)

    try:
        validate_source_config(config)
    except ConfigValidationError as exc:
        logger.error(f"[{config.source_name}] Invalid configuration: {exc.errors}")
        raise

    # Control table path reuses target's linked_service/container_name (see
    # the "Constants" cell) - built directly from config_dict here rather
    # than from config.target, since only those two raw fields are needed.
    target_dict = config_dict["target"]
    control_table_path = resolver.resolve(
        StorageLocation(
            linked_service=target_dict["linked_service"],
            container_name=target_dict["container_name"],
            storage_path=_CONTROL_TABLE_STORAGE_PATH,
        )
    )

    # Wire up this run's collaborators, then hand off to the orchestrator.
    fs_helper = MsSparkUtilsFileSystemHelper(logger=logger)
    layout_detector = SourceLayoutDetector(fs_helper)
    bronze_ingestor = BronzeIngestor(spark, fs_helper, logger)
    control_table = LoadControlTable(spark, control_table_path, register_catalog_table=True)
    orchestrator = BronzeIngestionOrchestrator(
        layout_detector, bronze_ingestor, control_table, logger
    )

    orchestrator.run(config, run_date=run_date or None)
