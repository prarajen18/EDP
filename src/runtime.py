"""Typed environment selection, packaged data settings, and execution inputs."""

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit

from constants import (
    DEPLOYMENT_ENVIRONMENTS,
    LAYER_SCHEMAS,
    Layer,
    Schema,
    SourceType,
    StorageRoot,
)

IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def validate_identifier(value: str) -> None:
    """Validate a catalog, schema, table, or column identifier.

    Args:
        value: Name to check against the product's identifier syntax.

    Raises:
        ValueError: If the value is not a valid identifier.
    """
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(
            "Catalog, schema, table, and column names must be identifiers."
        )


def validate_storage_root(value: str) -> None:
    """Validate a credential-free ABFSS storage-account root.

    Args:
        value: Root URI without a subfolder, query, or fragment.

    Raises:
        ValueError: If the URI is not an approved non-secret storage root.
    """
    parsed = urlsplit(value)
    if (
        parsed.scheme != "abfss"
        or not re.fullmatch(
            r"[a-z0-9-]+@[a-z0-9]+\.dfs\.core\.windows\.net", parsed.netloc
        )
        or parsed.query
        or parsed.fragment
        or any(part in {".", ".."} for part in parsed.path.split("/"))
        or any(character in value for character in ("'", "\\", "%"))
        or any(character.isspace() for character in value)
    ):
        raise ValueError(
            "Storage roots must be non-secret abfss:// Azure storage paths."
        )


def validate_relative_path(value: str) -> None:
    """Validate a relative storage path without traversal or URI components.

    Args:
        value: Slash-separated product path beneath a configured root.

    Raises:
        ValueError: If the path is empty, absolute, or contains unsafe syntax.
    """
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", value
    ):
        raise ValueError("Storage paths must be non-empty relative product paths.")


@dataclass(frozen=True)
class DeploymentSettings:
    """Environment selected by the bundle, without data-location overrides."""

    environment: str

    def __post_init__(self) -> None:
        """Reject deployment environments outside the supported set."""
        if self.environment not in DEPLOYMENT_ENVIRONMENTS:
            raise ValueError(
                f"environment must be one of {', '.join(DEPLOYMENT_ENVIRONMENTS)}."
            )


@dataclass(frozen=True)
class SourceSystem:
    """An environment-resolved source system, not a credential container."""

    source_type: SourceType
    location: str


@dataclass(frozen=True)
class PipelineDataSettings:
    """Resolved catalogs, schemas, volumes, sources and roots from packaged JSON."""

    target_catalog: str
    schemas: dict[str, str]
    volumes: dict[str, str]
    storage_roots: dict[str, str]
    sources: dict[str, SourceSystem]
    control_table: str
    control_table_path: str

    def namespace(self, schema_key: str | Layer) -> str:
        """Resolve a declared schema alias to a quoted catalog/schema namespace.

        Args:
            schema_key: Application or logical-layer schema alias.

        Returns:
            Quoted Unity Catalog namespace.
        """
        if schema_key not in self.schemas:
            raise ValueError(f"Unknown schema alias: {schema_key}")
        return f"`{self.target_catalog}`.`{self.schemas[schema_key]}`"

    def table_name(self, schema_key: str | Layer, table: str) -> str:
        """Build a quoted table name from a schema alias and table identifier.

        Args:
            schema_key: Application or logical-layer schema alias.
            table: Unqualified table identifier.

        Returns:
            Fully qualified, quoted Unity Catalog table name.
        """
        validate_identifier(table)
        return f"{self.namespace(schema_key)}.`{table}`"

    def storage_path(self, root: str | StorageRoot, path: str) -> str:
        """Resolve a relative path beneath one configured storage root.

        Args:
            root: Approved `raw` or `defined` storage alias.
            path: Validated path relative to that storage root.

        Returns:
            Absolute ABFSS path.
        """
        if root not in self.storage_roots:
            raise ValueError(f"Unknown storage root alias: {root}")
        validate_relative_path(path)
        return f"{self.storage_roots[root].rstrip('/')}/{path}"

    def external_path(
        self,
        layer: str | Layer,
        pipeline: str,
        path: str,
        *,
        schema_key: str | Schema | Layer | None = None,
        storage_root: str | StorageRoot | None = None,
    ) -> str:
        """Resolve an external destination segregated by layer and pipeline.

        Args:
            layer: Logical processing layer that owns the target.
            pipeline: Registered pipeline identifier.
            path: Target-relative suffix beneath the layer/pipeline prefix.
            schema_key: Optional schema alias, which must match the layer.
            storage_root: Optional root alias, which must match the layer schema.

        Returns:
            Absolute ABFSS target path.
        """
        layer = Layer(layer)
        schema = LAYER_SCHEMAS[layer]
        schema_key = layer if schema_key is None else schema_key
        self.namespace(schema_key)
        if self.schemas[schema_key] != schema:
            raise ValueError("External target schema must match its pipeline layer.")
        root = StorageRoot(schema)
        if storage_root is not None and storage_root != root:
            raise ValueError("External storage root must match its pipeline layer.")
        validate_identifier(pipeline)
        validate_relative_path(path)
        return self.storage_path(root, f"{layer}/{pipeline}/{path}")


@dataclass(frozen=True)
class RunParameters:
    """UTC half-open execution window and a stable retry identifier."""

    window_start: datetime
    window_end: datetime
    batch_id: str

    def __post_init__(self) -> None:
        """Validate the UTC window and normalize timestamps to UTC."""
        if self.window_start.tzinfo is None or self.window_end.tzinfo is None:
            raise ValueError("Execution window timestamps require a timezone.")
        if self.window_start >= self.window_end:
            raise ValueError("window_start must be earlier than window_end.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", self.batch_id):
            raise ValueError(
                "batch_id must be 1-128 letters, digits, underscores or hyphens."
            )
        object.__setattr__(
            self, "window_start", self.window_start.astimezone(timezone.utc)
        )
        object.__setattr__(self, "window_end", self.window_end.astimezone(timezone.utc))

    @classmethod
    def from_strings(
        cls, window_start: str, window_end: str, batch_id: str
    ) -> "RunParameters":
        """Parse string inputs into a validated UTC execution window.

        Args:
            window_start: ISO-8601 start timestamp with an explicit timezone.
            window_end: ISO-8601 exclusive end timestamp with an explicit timezone.
            batch_id: Stable, path-safe retry identifier.

        Returns:
            Validated run parameters with timestamps normalized to UTC.
        """
        return cls(
            datetime.fromisoformat(window_start),
            datetime.fromisoformat(window_end),
            batch_id,
        )
