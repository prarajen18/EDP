
# ======================================================================
# Cell 2
# ======================================================================
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict

try:
    from notebookutils import mssparkutils
except ImportError:
    mssparkutils = None

# ======================================================================
# Cell 4
# ======================================================================
# Fixed catalog schema (database) names - see Confluence: [PLACEHOLDER -
# catalog naming convention]. Bronze/audit are wired up; silver/gold are
# reserved for when those layers exist.
BRONZE_CATALOG_SCHEMA = "bronze"
SILVER_CATALOG_SCHEMA = "silver"    # not yet used - Silver isn't built yet
GOLD_CATALOG_SCHEMA = "gold"        # not yet used - Gold isn't built yet
AUDIT_CATALOG_SCHEMA = "audit"      # used by LoadControlTable
LOGGING_CATALOG_SCHEMA = "logging"  # not applicable yet - see AdpLogger/Splunk


class SourceLayout(Enum):
    """See Confluence: [PLACEHOLDER - SourceLayout reference] for what
    each value means and how to pick one.
    """
    # Dated: source has load_dt= (or similar) folders to discover.
    ROOT_PARTITIONED_DELTA = "root_partitioned_delta"
    PER_PARTITION_DELTA = "per_partition_delta"
    DATED_PLAIN_FILES = "dated_plain_files"
    # Flat: single location, no dated folders. Requires run_date.
    FLAT_DELTA = "flat_delta"
    FLAT_FILES = "flat_files"


FLAT_LAYOUTS = {SourceLayout.FLAT_DELTA, SourceLayout.FLAT_FILES}


class Stage(Enum):
    # Single stage today - source is read once, archived, and written
    # straight to Bronze. SILVER/GOLD are future additions here.
    BRONZE = "BRONZE"


class LayoutDriftPolicy(Enum):
    FAIL = "fail"                                     # raise on layout mismatch
    WARN_AND_USE_DETECTED = "warn_and_use_detected"    # log + proceed with detected layout


def _to_enum(enum_class, value, field_name: str):
    """Turn text from the pipeline into an enum value, with a clear error.

    Args:
        enum_class: The Enum to convert into (e.g. SourceLayout).
        value: The text (or enum value) to convert.
        field_name: Name used in the error message, e.g. "source.expected_layout".

    Returns:
        The matching enum member.

    Raises:
        ConfigValidationError: If value is not one of the allowed values.
    """
    try:
        return enum_class(value)
    except ValueError:
        allowed = [member.value for member in enum_class]
        raise ConfigValidationError(
            [f"{field_name} must be one of {allowed}, got {value!r}."]
        ) from None


@dataclass
class StorageLocation:
    """A place in storage: linked service + container + path.

    resolved_path starts empty. build_source_config fills it in with the
    full abfss:// URL, and that URL is what the rest of the framework uses.
    """

    linked_service: str
    container_name: str
    storage_path: str
    resolved_path: str = ""


@dataclass
class SourceLocation:
    """Where the source data lives and how to read it.

    The first three fields are the same as StorageLocation. Each section
    lists its own fields (no inheritance) so one class tells the whole story.

    See Confluence: [PLACEHOLDER - source_config_json shape].
    """

    linked_service: str
    container_name: str
    storage_path: str
    expected_layout: SourceLayout        # required - see SourceLayout above
    file_format: str = "parquet"         # used by the plain-file layouts
    partition_pattern: str = "load_dt="  # folder prefix, e.g. "edl_load_dt="
    partition_column: str = "load_dt"    # column used to filter source + stamp Bronze
    partition_datetime_format: str = ""  # strptime format, e.g. "%Y-%m-%dT%H:%M:%S"
    watermark_column: str = ""           # set it to read only rows newer than Bronze's max
    is_full_snapshot: bool = True        # True = each delivery is the complete picture
    layout_drift_policy: LayoutDriftPolicy = LayoutDriftPolicy.FAIL
    resolved_path: str = ""

    def __post_init__(self) -> None:
        """Turn the enum fields from text into real enum values."""
        self.expected_layout = _to_enum(SourceLayout, self.expected_layout, "source.expected_layout")
        self.layout_drift_policy = _to_enum(
            LayoutDriftPolicy, self.layout_drift_policy, "source.layout_drift_policy"
        )


@dataclass
class TargetLocation:
    """Where the data is written and how the write behaves.

    Named "target" (not "bronze") so it still fits if another layer
    becomes the target later.

    See Confluence: [PLACEHOLDER - source_config_json shape].
    """

    linked_service: str
    container_name: str
    storage_path: str
    target_file_size_mb: int = 128               # target size per output file
    validate_schema_drift: bool = True           # dropped/retyped columns raise; new columns warn
    register_bronze_catalog_table: bool = True   # registers bronze.<source_name> in the metastore
    is_full_load: bool = False                   # one-off full reload trigger
    resolved_path: str = ""


@dataclass
class SourceConfig:
    """Per-source config - a container of the three typed sections that
    make up source_config_json, matching the existing extraction
    template's ExtractionRunConfig pattern (a config made of named
    sub-configs, not one flat bag of fields). source_name is the one
    field that doesn't belong to any single section (it names the whole
    run, used for logging/audit/catalog naming throughout).

    Field access elsewhere in the framework always goes through the
    section it belongs to - e.g. config.source.watermark_column,
    config.target.target_file_size_mb, config.archive.resolved_path -
    never a flat config.<name>.

    See Confluence: [PLACEHOLDER - SourceConfig field reference] for what
    each field does and how they interact.
    """

    source_name: str
    source: SourceLocation
    archive: StorageLocation
    target: TargetLocation

# ======================================================================
# Cell 6
# ======================================================================
class SourceListingError(Exception):
    """Raised when we cannot read a storage path (no permission, folder
    missing, or any other storage error). The notebook fails, so Airflow
    retries and the team is alerted. Returning an empty list instead would
    look like "no new data" and the run would succeed with nothing loaded.
    """


class FileSystemHelper(ABC):
    @abstractmethod
    def list_subdirectories(self, path: str) -> list[str]:
        """List immediate subdirectory names under a path.

        Args:
            path: Directory path to list.

        Returns:
            Subdirectory names (not full paths). An existing folder with
            no subfolders returns [].

        Raises:
            SourceListingError: If the path cannot be listed.
        """

    @abstractmethod
    def path_exists(self, path: str) -> bool:
        """Check whether a path exists.

        Args:
            path: Path to check.

        Returns:
            True if the path exists.
        """


class MsSparkUtilsFileSystemHelper(FileSystemHelper):
    """Synapse/Fabric-native implementation, using mssparkutils.

    Note: dbutils.fs has no direct equivalent of .exists() - implement
    path_exists via try/except around ls() when porting to Databricks.
    """

    def __init__(self, logger=None) -> None:
        """Bind to mssparkutils.fs.

        Args:
            logger: Optional AdpLogger (or compatible) for permission/error
                visibility on path_exists() checks. Silent if omitted.

        Raises:
            RuntimeError: If not running inside a Synapse/Fabric notebook.
        """
        if mssparkutils is None:
            raise RuntimeError("mssparkutils is only available inside a Synapse/Fabric notebook.")
        self._fs = mssparkutils.fs
        self._logger = logger

    def list_subdirectories(self, path: str) -> list[str]:
        """List immediate subdirectory names under a path.

        See Confluence: [PLACEHOLDER - directory listing / error visibility]
        for the 403 vs. 404 vs. other-error distinction and isDir detection.

        Args:
            path: Directory path to list.

        Returns:
            Subdirectory names (not full paths). An existing folder with
            no subfolders returns [].

        Raises:
            SourceListingError: If the path is missing (404), we have no
                permission (403), or any other error happens.
        """
        try:
            entries = self._fs.ls(path)
        except Exception as e:
            message = str(e)
            if "403" in message:
                reason = "no permission to list"
            elif "404" in message:
                reason = "path does not exist"
            else:
                reason = "unexpected error listing"
            if self._logger:
                self._logger.error(f"{reason}: {path} ({e})")
            raise SourceListingError(f"Cannot list {path}: {reason}.") from e

        subdirectories = []
        for entry in entries:
            is_dir = getattr(entry, "isDir", None)
            if is_dir is None:
                # isDir not exposed on this FileInfo implementation - fall
                # back to the trailing-slash convention some environments use.
                is_dir = entry.name.endswith("/")
            if is_dir:
                subdirectories.append(entry.name.rstrip("/"))
        return subdirectories

    def path_exists(self, path: str) -> bool:
        """Check whether a path exists.

        See Confluence: [PLACEHOLDER - directory listing / error visibility]
        for the 403 vs. 404 vs. other-error distinction.

        Args:
            path: Path to check.

        Returns:
            True if the path exists, False if it is confirmed missing (404).

        Raises:
            SourceListingError: On a permission error (403) or any other
                error, because then we do not know if the path exists.
        """
        try:
            return bool(self._fs.exists(path))
        except Exception as e:
            message = str(e)
            if "404" in message:
                return False
            reason = "no permission to check" if "403" in message else "unexpected error checking"
            if self._logger:
                self._logger.error(f"{reason}: {path} ({e})")
            raise SourceListingError(f"Cannot check {path}: {reason}.") from e

# ======================================================================
# Cell 8
# ======================================================================
class SourceLayoutDetector:
    """Detects how a source physically stores its data - not assumed,
    since this varies per source (see SourceLayout above). Two entry
    points because dated and flat sources need structurally different
    checks: dated inspects a sample partition folder; flat has no
    partition folder to inspect at all.
    """

    def __init__(self, fs_helper: FileSystemHelper) -> None:
        """Store the filesystem helper used for detection checks."""
        self._fs = fs_helper

    def detect_dated_layout(self, config: SourceConfig, sample_partition: str) -> SourceLayout:
        """Classify a dated source by checking for _delta_log at the source
        root vs. inside a sample partition folder.

        Args:
            config: Source configuration.
            sample_partition: One discovered partition folder name to inspect.

        Returns:
            ROOT_PARTITIONED_DELTA, PER_PARTITION_DELTA, or DATED_PLAIN_FILES.
        """
        if self._fs.path_exists(f"{config.source.resolved_path.rstrip('/')}/_delta_log"):
            return SourceLayout.ROOT_PARTITIONED_DELTA

        partition_path = f"{config.source.resolved_path.rstrip('/')}/{sample_partition}"
        if self._fs.path_exists(f"{partition_path}/_delta_log"):
            return SourceLayout.PER_PARTITION_DELTA

        return SourceLayout.DATED_PLAIN_FILES

    def detect_flat_layout(self, config: SourceConfig) -> SourceLayout:
        """Classify a flat (single-location) source by checking for
        _delta_log directly at the source root.

        Args:
            config: Source configuration.

        Returns:
            FLAT_DELTA or FLAT_FILES.
        """
        if self._fs.path_exists(f"{config.source.resolved_path.rstrip('/')}/_delta_log"):
            return SourceLayout.FLAT_DELTA
        return SourceLayout.FLAT_FILES

# ======================================================================
# Cell 10
# ======================================================================
class ConfigValidationError(Exception):
    """Raised with every validation problem found, not just the first."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors))


def validate_source_config(config: SourceConfig) -> None:
    """Validate a SourceConfig, collecting every problem before raising.

    See Confluence: [PLACEHOLDER - config validation] for the full field
    checklist and how this relates to runtime drift checks elsewhere.

    Args:
        config: SourceConfig to validate.

    Raises:
        ConfigValidationError: If one or more fields are invalid.
    """
    errors: list[str] = []

    # Each key names the section it belongs to (config.source.xxx etc.) so
    # an error message points straight at the right part of source_config_json.
    required_string_fields = {
        "source_name": config.source_name,
        "source.resolved_path": config.source.resolved_path,
        "archive.resolved_path": config.archive.resolved_path,
        "target.resolved_path": config.target.resolved_path,
        "source.partition_pattern": config.source.partition_pattern,
        "source.partition_column": config.source.partition_column,
        "source.file_format": config.source.file_format,
    }
    for field_name, value in required_string_fields.items():
        if not value:
            errors.append(f"{field_name} must not be empty.")

    if config.target.target_file_size_mb <= 0:
        errors.append(
            f"target.target_file_size_mb must be positive, got {config.target.target_file_size_mb}."
        )

    # (expected_layout / layout_drift_policy are already checked: SourceLocation
    # turns them into enum values and rejects anything else when it is built.)
    if config.source.expected_layout in FLAT_LAYOUTS:
        if not config.source.partition_pattern:
            errors.append(
                "source.partition_pattern must not be empty even for flat layouts "
                "(used as the synthetic partition name's prefix)."
            )

    if config.source.watermark_column:
        if config.source.is_full_snapshot:
            errors.append(
                "source.watermark_column requires source.is_full_snapshot=False - a "
                "watermark-filtered read is inherently a partial increment, not a complete "
                "picture, so wholesale-overwriting Bronze with it (is_full_snapshot's normal "
                "write behavior) would destroy everything Bronze already accumulated."
            )
        if config.source.expected_layout is SourceLayout.PER_PARTITION_DELTA:
            errors.append(
                "source.watermark_column is not valid with expected_layout "
                "PER_PARTITION_DELTA - each partition there is a separate standalone "
                "table, not one location Spark can query as a whole the way it can for "
                "a single Hive-partitioned Delta table or a single directory of dated "
                "plain-file partitions."
            )

    if errors:
        raise ConfigValidationError(errors)

# ======================================================================
# Cell 12
# ======================================================================
class PathResolver:
    """Resolves StorageLocations (linked_service + container + path) into
    abfss:// path strings via StorageConnector, caching one connector per
    linked_service.

    See Confluence: [PLACEHOLDER - path resolution] for why this is the
    one place with a StorageConnector dependency.

    Synapse %run split note: requires %run /library/StorageConnector to
    already be loaded before nb_util.
    """

    def __init__(self, logger) -> None:
        """Store the logger passed to each StorageConnector's .attach().

        Args:
            logger: AdpLogger or compatible, passed to StorageConnector.attach().
        """
        self._logger = logger
        self._connectors: dict = {}

    def resolve(self, location: StorageLocation) -> str:
        """Resolve a StorageLocation into an abfss:// path string.

        Args:
            location: linked_service + container_name + storage_path.

        Returns:
            Full abfss:// path.
        """
        connector = self._get_connector(location.linked_service)
        return f"abfss://{location.container_name}@{connector.connection_settings['fqdn']}/{location.storage_path}"

    def _get_connector(self, linked_service: str):
        """Get the cached StorageConnector for one linked_service, creating
        and attaching it on first use.

        Args:
            linked_service: Linked service name.

        Returns:
            An attached StorageConnector.
        """
        if linked_service not in self._connectors:
            connector = StorageConnector(linked_service)  # noqa: F821 - %run global in Synapse
            connector.attach(self._logger)
            self._connectors[linked_service] = connector
        return self._connectors[linked_service]

# ======================================================================
# Cell 14
# ======================================================================
def load_config_dict(value: str) -> dict:
    """Turn the pipeline's source_config text into a dict.

    A Synapse notebook activity can only pass string, int, float or bool,
    so the config always arrives as JSON text.

    Args:
        value: The source_config notebook parameter (JSON text).

    Returns:
        The config as a dict.

    Raises:
        ConfigValidationError: If the text is empty, is not valid JSON, or
            is not a JSON object.
    """
    if not value or not value.strip():
        raise ConfigValidationError(["source_config is empty."])
    try:
        config_dict = json.loads(value)
    except json.JSONDecodeError as error:
        raise ConfigValidationError([f"source_config is not valid JSON: {error}"]) from None
    if not isinstance(config_dict, dict):
        raise ConfigValidationError(["source_config must be a JSON object, like {...}."])
    return config_dict


def _make_section(section_class, config_dict: dict, section_name: str):
    """Create one config section (source, archive or target) from the config.

    Args:
        section_class: SourceLocation, StorageLocation or TargetLocation.
        config_dict: The whole config dict.
        section_name: Key of the section inside config_dict.

    Returns:
        The new section object.

    Raises:
        ConfigValidationError: If the section is missing, or has a missing
            or unknown key (the message names the key).
    """
    if section_name not in config_dict:
        raise ConfigValidationError([f"Config is missing the '{section_name}' section."])
    try:
        return section_class(**config_dict[section_name])
    except TypeError as error:
        raise ConfigValidationError([f"'{section_name}' section: {error}"]) from None


def build_source_config(config_dict: dict, resolver: PathResolver) -> SourceConfig:
    """Build a SourceConfig from the pipeline's config dict.

    Each section (source / archive / target) becomes its own object, then
    gets its full abfss:// path filled in through the PathResolver.

    Args:
        config_dict: Dict with source_name + source + archive + target.
        resolver: PathResolver used to build each section's resolved_path.

    Returns:
        The SourceConfig, ready for validate_source_config.
    """
    source = _make_section(SourceLocation, config_dict, "source")
    archive = _make_section(StorageLocation, config_dict, "archive")
    target = _make_section(TargetLocation, config_dict, "target")

    for section in (source, archive, target):
        section.resolved_path = resolver.resolve(section)

    return SourceConfig(
        source_name=config_dict.get("source_name", ""),
        source=source,
        archive=archive,
        target=target,
    )
