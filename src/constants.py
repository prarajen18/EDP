"""Stable pipeline contracts and shared Spark settings, not deployment values."""

from enum import StrEnum

LOGGER_NAME = "example_data_product"
CONFIG_PACKAGE = "shared.configuration"
PIPELINES_PACKAGE = "pipelines"
CONFIG_SCHEMA_VERSION = 2
CONFIG_SCHEMA_FILE = f"schema-v{CONFIG_SCHEMA_VERSION}.json"
APPLICATION_CONFIG_FILE = f"application-v{CONFIG_SCHEMA_VERSION}.json"
DEFAULT_FILE_FORMAT = "parquet"
SUPPORTED_FILE_FORMATS = (DEFAULT_FILE_FORMAT, "json", "csv", "orc")
DEPLOYMENT_ENVIRONMENTS = ("dev", "test", "prod")
ENVIRONMENT_CONFIG_FILES = {
    environment: f"environment-{environment}-v{CONFIG_SCHEMA_VERSION}.json"
    for environment in DEPLOYMENT_ENVIRONMENTS
}

DEFAULT_PARTITION_COLUMN = "load_dt"
DELTA_FORMAT = "delta"
DELTA_LOG_DIRECTORY = "_delta_log"
SPARK_TIMESTAMP_TYPE = "timestamp"
SPARK_TIMEZONE_SETTING = "spark.sql.session.timeZone"
SPARK_TIMEZONE = "UTC"
MAX_RECORDS_PER_FILE_OPTION = "maxRecordsPerFile"
RECURSIVE_FILE_LOOKUP_OPTION = "recursiveFileLookup"


class Layer(StrEnum):
    """Data-processing layers, independent of named pipelines."""

    BRONZE = "bronze"
    SILVER = "silver"
    GOLD = "gold"


class Schema(StrEnum):
    """Product schemas, independent of logical processing layers."""

    RAW = "raw"
    DEFINED = "defined"


class StorageRoot(StrEnum):
    """Approved external storage aliases."""

    RAW = "raw"
    DEFINED = "defined"


LAYER_SCHEMAS = {
    Layer.BRONZE: Schema.RAW,
    Layer.SILVER: Schema.DEFINED,
    Layer.GOLD: Schema.DEFINED,
}


class Operation(StrEnum):
    """Implemented, explicit pipeline behaviors."""

    EXTRACT = "extract"
    TRANSFORM = "transform"
    NO_IO_EXAMPLE = "no_io_example"


class SourceType(StrEnum):
    STORAGE = "storage"
    UNITY_CATALOG = "unity_catalog"


class TargetType(StrEnum):
    MANAGED = "managed"
    EXTERNAL = "external"


FILE_READ_OPTIONS = frozenset(
    {
        "header",
        "delimiter",
        "sep",
        "quote",
        "escape",
        "encoding",
        "multiLine",
        "nullValue",
        "dateFormat",
        "timestampFormat",
        "mode",
        "inferSchema",
        "enforceSchema",
        "ignoreLeadingWhiteSpace",
        "ignoreTrailingWhiteSpace",
        "pathGlobFilter",
    }
)


class RunStatus(StrEnum):
    """Persisted load-control statuses."""

    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class WriteMode(StrEnum):
    """Delta write strategies used by extraction and load control."""

    APPEND = "append"
    OVERWRITE = "overwrite"


class AuditColumn(StrEnum):
    """Stable column names shared by Bronze and load-control data."""

    SOURCE_NAME = "source_name"
    PARTITION_NAME = "partition_name"
    STAGE = "stage"
    SOURCE_LAYOUT = "source_layout"
    ROW_COUNT = "row_count"
    BATCH_ID = "batch_id"
    STATUS = "status"
    ERROR_MESSAGE = "error_message"
    STARTED_AT = "started_at"
    COMPLETED_AT = "completed_at"
    EXTRACT_TIMESTAMP = "extract_timestamp"
    IS_FULL_SNAPSHOT = "is_full_snapshot"
    PIPELINE_ID = "pipeline_id"
