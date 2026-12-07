"""Validated dataset models shared by bronze, silver, and gold pipelines."""

from dataclasses import dataclass, field
from enum import Enum

from constants import (
    DEFAULT_FILE_FORMAT,
    DEFAULT_PARTITION_COLUMN,
    FILE_READ_OPTIONS,
    Layer,
    TargetType,
)
from runtime import validate_identifier


class SourceLayout(Enum):
    """Supported physical source layouts."""

    ROOT_PARTITIONED_DELTA = "root_partitioned_delta"
    PER_PARTITION_DELTA = "per_partition_delta"
    DATED_PLAIN_FILES = "dated_plain_files"
    FLAT_DELTA = "flat_delta"
    FLAT_FILES = "flat_files"
    TABLE_DELTA = "table_delta"


FLAT_LAYOUTS = {SourceLayout.FLAT_DELTA, SourceLayout.FLAT_FILES}


class LayoutDriftPolicy(Enum):
    FAIL = "fail"
    WARN_AND_USE_DETECTED = "warn_and_use_detected"


@dataclass
class StorageLocation:
    """Relative product path resolved against a packaged environment setting."""

    storage_path: str = ""
    resolved_path: str = ""


@dataclass
class SourceLocation(StorageLocation):
    """Stable reading and partition-discovery behavior."""

    expected_layout: SourceLayout = SourceLayout.DATED_PLAIN_FILES
    file_format: str = DEFAULT_FILE_FORMAT
    partition_pattern: str = f"{DEFAULT_PARTITION_COLUMN}="
    partition_column: str = DEFAULT_PARTITION_COLUMN
    partition_datetime_format: str = ""
    watermark_column: str = ""
    is_full_snapshot: bool = True
    layout_drift_policy: LayoutDriftPolicy = LayoutDriftPolicy.FAIL
    table_name: str = ""
    read_options: dict[str, str | bool] = field(default_factory=dict)
    read_schema: str = ""

    def __post_init__(self) -> None:
        """Normalize source enums and reject unapproved file-read options.

        Raises:
            ValueError: If a layout, drift policy, or read option is unsupported.
        """
        self.expected_layout = SourceLayout(self.expected_layout)
        self.layout_drift_policy = LayoutDriftPolicy(self.layout_drift_policy)
        if not isinstance(self.read_options, dict) or any(
            name not in FILE_READ_OPTIONS or type(value) not in (str, bool)
            for name, value in self.read_options.items()
        ):
            raise ValueError("File read options must be approved non-secret options.")


@dataclass
class TargetLocation(StorageLocation):
    """Stable Delta write settings."""

    table_name: str = ""
    table_type: TargetType = TargetType.EXTERNAL
    target_file_size_mb: int = 128
    max_records_per_file: int = 1000000
    validate_schema_drift: bool = True
    is_full_load: bool = False

    def __post_init__(self) -> None:
        """Normalize the configured target type to its enum value."""
        self.table_type = TargetType(self.table_type)


@dataclass
class DatasetConfig:
    """A resolved dataset; source_name retains the logical dataset/audit identity."""

    source_name: str
    source: SourceLocation
    target: TargetLocation
    namespace: str = ""
    control_table: str = ""
    pipeline_id: str = ""
    layer: Layer = Layer.BRONZE
    control_table_path: str = ""

    @property
    def table_name(self) -> str:
        """Return the fully qualified table name for this dataset.

        Returns:
            Quoted namespace and unqualified target table name.
        """
        return f"{self.namespace}.`{self.target.table_name}`"

    @property
    def control_table_name(self) -> str:
        """Return the fully qualified operational control-table name.

        Returns:
            Configured control-table identifier.
        """
        return self.control_table


class ConfigValidationError(ValueError):
    """Invalid packaged configuration."""

    def __init__(self, errors: list[str]) -> None:
        """Store validation messages and combine them into the exception text.

        Args:
            errors: Individual configuration validation failures.
        """
        self.errors = errors
        super().__init__("; ".join(errors))


def validate_dataset_config(config: DatasetConfig) -> None:
    """Validate dataset identifiers, locations, and extraction/write settings.

    Args:
        config: Resolved source, target, and execution settings for one dataset.

    Raises:
        ConfigValidationError: If one or more dataset settings are incompatible.
        ValueError: If an identifier is invalid.
    """
    validate_identifier(config.source_name)
    validate_identifier(config.source.partition_column)
    validate_identifier(config.target.table_name)
    validate_identifier(config.pipeline_id)
    if config.source.watermark_column:
        validate_identifier(config.source.watermark_column)
    errors = []
    for name, value in {
        "source.location": config.source.table_name or config.source.resolved_path,
        "control_table": config.control_table,
        "source.partition_pattern": config.source.partition_pattern,
        "source.file_format": config.source.file_format,
    }.items():
        if not value:
            errors.append(f"{name} must not be empty.")
    if (
        config.target.table_type is TargetType.EXTERNAL
        and not config.target.resolved_path
    ):
        errors.append("External targets require a configured storage location.")
    if config.target.table_type is TargetType.MANAGED and config.target.resolved_path:
        errors.append("Managed targets must not specify a storage location.")
    if (
        config.target.target_file_size_mb <= 0
        or config.target.max_records_per_file <= 0
    ):
        errors.append("Target file sizing settings must be positive.")
    if config.source.partition_pattern != f"{config.source.partition_column}=":
        errors.append("partition_pattern must match partition_column followed by '='.")
    if config.source.watermark_column:
        if config.target.is_full_load:
            errors.append(
                "Window-bounded watermark extraction cannot overwrite the full table."
            )
        if config.source.is_full_snapshot:
            errors.append("watermark_column requires is_full_snapshot=False.")
        if config.source.expected_layout is SourceLayout.PER_PARTITION_DELTA:
            errors.append(
                "watermark_column cannot read standalone per-partition tables."
            )
    if errors:
        raise ConfigValidationError(errors)
