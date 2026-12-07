"""Resolve named pipelines and their datasets exclusively from packaged JSON."""

import json
import re
from dataclasses import dataclass, fields
from enum import Enum
from importlib.resources import files
from typing import Any, get_type_hints

from shared.transform.handlers import get_transformation_handler
from shared.transform.models import (
    TransformationConfiguration,
    TransformationOutput,
)
from ..extract.models import (
    DatasetConfig,
    SourceLayout,
    SourceLocation,
    TargetLocation,
    validate_dataset_config,
)
from constants import (
    APPLICATION_CONFIG_FILE,
    CONFIG_PACKAGE,
    CONFIG_SCHEMA_VERSION,
    ENVIRONMENT_CONFIG_FILES,
    LAYER_SCHEMAS,
    PIPELINES_PACKAGE,
    SUPPORTED_FILE_FORMATS,
    Layer,
    Operation,
    SourceType,
    StorageRoot,
    TargetType,
)
from runtime import (
    DeploymentSettings,
    PipelineDataSettings,
    SourceSystem,
    validate_identifier,
    validate_relative_path,
    validate_storage_root,
)


def _record(
    data: Any, required: set[str], optional: set[str] | frozenset[str] = frozenset()
) -> dict[str, Any]:
    """Validate an object against its allowed field names.

    Args:
        data: Configuration value expected to be a dictionary.
        required: Field names that must be present.
        optional: Additional allowed field names.

    Returns:
        The validated dictionary.

    Raises:
        ValueError: If fields are missing, unknown, or the value is not a dict.
    """
    if (
        not isinstance(data, dict)
        or not required <= data.keys()
        or data.keys() - required - optional
    ):
        raise ValueError("Configuration object has unknown or missing fields.")
    return data


def _identifier(value: Any) -> str:
    """Validate and return a catalog-style identifier.

    Args:
        value: Candidate identifier from packaged configuration.

    Returns:
        The validated string identifier.
    """
    validate_identifier(value)
    return value


def _read_json(package: str, *resource_path: str) -> Any:
    """Read and decode one JSON resource from an installed package.

    Args:
        package: Importable package containing the resource.
        *resource_path: Resource path components beneath that package.

    Returns:
        The decoded JSON value.
    """
    return json.loads(
        files(package).joinpath(*resource_path).read_text(encoding="utf-8")
    )


def _document(package: str, *resource_path: str) -> dict[str, Any]:
    """Read a versioned JSON object and enforce the supported schema version.

    Args:
        package: Importable package containing the resource.
        *resource_path: Resource path components beneath that package.

    Returns:
        The versioned configuration object.

    Raises:
        ValueError: If the document is not an object or has an unsupported version.
    """
    data = _read_json(package, *resource_path)
    if (
        not isinstance(data, dict)
        or type(data.get("schema_version")) is not int
        or data["schema_version"] != CONFIG_SCHEMA_VERSION
    ):
        raise ValueError("Unsupported configuration schema_version.")
    return data


@dataclass(frozen=True)
class RegisteredPipeline:
    """A stable configuration key bound to its layer and packaged resource."""

    pipeline: str
    layer: Layer
    resource_path: tuple[str, str, str]


def _pipeline_registry() -> dict[str, RegisteredPipeline]:
    """Discover pipeline configs and bind keys to validated layer/package paths.

    Returns:
        Mapping from configuration key to its registered pipeline definition.

    Raises:
        ValueError: If a config is misplaced, duplicated, or internally inconsistent.
    """
    registry = {}
    pipeline_layers = {}
    root = files(PIPELINES_PACKAGE)
    for directory in root.iterdir():
        if directory.name.startswith((".", "__")):
            continue
        if not directory.is_dir():
            if directory.name.endswith(".json"):
                raise ValueError(
                    "Pipeline configurations must belong to a layer and pipeline folder."
                )
            continue
        layer = Layer(directory.name)
        for pipeline_directory in directory.iterdir():
            if pipeline_directory.name.startswith((".", "__")):
                continue
            if not pipeline_directory.is_dir():
                if pipeline_directory.name.endswith(".json"):
                    raise ValueError(
                        "Pipeline configurations must belong to a named pipeline folder."
                    )
                continue
            _identifier(pipeline_directory.name)
            for resource in pipeline_directory.iterdir():
                if not resource.is_file() or not resource.name.endswith(".json"):
                    continue
                key = resource.name.removesuffix(".json")
                if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key):
                    raise ValueError(f"Invalid packaged configuration key: {key}")
                if key in registry:
                    raise ValueError(f"Duplicate packaged configuration key: {key}")
                path = (layer.value, pipeline_directory.name, resource.name)
                data = _document(PIPELINES_PACKAGE, *path)
                pipeline = _identifier(data.get("pipeline"))
                if Layer(data.get("layer")) is not layer:
                    raise ValueError(
                        f"Configuration {key} does not match its layer folder."
                    )
                if (
                    pipeline in pipeline_layers
                    and pipeline_layers[pipeline] is not layer
                ):
                    raise ValueError(
                        f"Pipeline {pipeline} cannot belong to multiple layers."
                    )
                pipeline_layers[pipeline] = layer
                registry[key] = RegisteredPipeline(pipeline, layer, path)
    return dict(sorted(registry.items()))


PIPELINE_REGISTRY = _pipeline_registry()
CONFIG_PIPELINES = {key: item.pipeline for key, item in PIPELINE_REGISTRY.items()}


@dataclass(frozen=True)
class PipelineConfiguration:
    """One named pipeline with either extract datasets or a transformation contract."""

    pipeline: str
    layer: Layer
    config_key: str
    operation: Operation
    datasets: tuple[DatasetConfig, ...] = ()
    transformation: TransformationConfiguration | None = None


def _identifier_map(value: Any) -> dict[str, str]:
    """Validate and normalize a non-empty map of configuration aliases.

    Args:
        value: Alias-to-identifier object from environment or application JSON.

    Returns:
        Dictionary containing validated aliases and values.
    """
    if not isinstance(value, dict) or not value:
        raise ValueError("Catalog/schema aliases must be non-empty objects.")
    return {_identifier(key): _identifier(item) for key, item in value.items()}


def _lookup(values: dict[str, Any], key: Any, description: str) -> Any:
    """Resolve a declared alias or reject an unknown configuration reference.

    Args:
        values: Mapping of valid aliases to resolved values.
        key: Alias to resolve.
        description: Human-readable alias category used in errors.

    Returns:
        The value registered for `key`.
    """
    if not isinstance(key, str) or key not in values:
        raise ValueError(f"Unknown {description} alias: {key}")
    return values[key]


def load_data_settings(environment: str) -> PipelineDataSettings:
    """Resolve packaged catalog, schema, source, and storage settings.

    Args:
        environment: Selected `dev`, `test`, or `prod` environment.

    Returns:
        Validated settings for target tables, control storage, and source systems.
    """
    DeploymentSettings(environment)
    selected = _record(
        _document(CONFIG_PACKAGE, ENVIRONMENT_CONFIG_FILES[environment]),
        {
            "schema_version",
            "environment",
            "catalogs",
            "storage_roots",
            "sources",
            "target_catalog",
            "control_table",
        },
    )
    if selected["environment"] != environment:
        raise ValueError(
            "Configuration environment must match the selected environment."
        )
    application = _record(
        _document(CONFIG_PACKAGE, APPLICATION_CONFIG_FILE),
        {"schema_version", "schemas"},
        {"volumes"},
    )
    catalogs = _identifier_map(selected["catalogs"])
    schemas = _identifier_map(application["schemas"])
    expected_aliases = {layer.value for layer in Layer} | {"raw", "defined"}
    if schemas.keys() != expected_aliases or set(schemas.values()) != {
        "raw",
        "defined",
    }:
        raise ValueError(
            "Application configuration must define only raw and defined schemas."
        )
    if not set(Layer) <= schemas.keys():
        raise ValueError(
            "Application configuration must define bronze, silver and gold schemas."
        )
    if any(schemas[layer] != schema for layer, schema in LAYER_SCHEMAS.items()):
        raise ValueError("Layer schema aliases must match the medallion mapping.")
    volumes = (
        _identifier_map(application["volumes"]) if "volumes" in application else {}
    )
    roots = selected["storage_roots"]
    if not isinstance(roots, dict) or set(roots) != set(StorageRoot):
        raise ValueError("storage_roots must define only raw and defined roots.")
    for name, path in roots.items():
        _identifier(name)
        if not isinstance(path, str):
            raise ValueError("Storage roots must be strings.")
        validate_storage_root(path)
        account_tier = "raw" if name == StorageRoot.RAW else "std"
        if path != (
            f"abfss://adherence-adp@edlcore{account_tier}eu{environment}0001"
            ".dfs.core.windows.net"
        ):
            raise ValueError(
                "Storage roots must use the approved container and account "
                "for the selected environment."
            )
    sources = selected["sources"]
    if not isinstance(sources, dict):
        raise ValueError("sources must be an object.")
    resolved = {}
    for name, source in sources.items():
        _identifier(name)
        if not isinstance(source, dict):
            raise ValueError("Each source system must be an object.")
        kind = SourceType(source.get("type"))
        if kind is SourceType.STORAGE:
            _record(source, {"type", "root"}, {"storage_path"})
            location = _lookup(roots, source["root"], "storage root").rstrip("/")
            if "storage_path" in source:
                validate_relative_path(source["storage_path"])
                location += f"/{source['storage_path']}"
        else:
            _record(source, {"type", "catalog", "schema"})
            catalog = _lookup(catalogs, source["catalog"], "catalog")
            schema = _lookup(schemas, source["schema"], "schema")
            location = f"`{catalog}`.`{schema}`"
        resolved[name] = SourceSystem(kind, location)
    control = _record(
        selected["control_table"],
        {"catalog", "schema", "table", "storage_root", "storage_path"},
    )
    control_schema = _lookup(schemas, control["schema"], "schema")
    control_root_alias = control["storage_root"]
    control_root = _lookup(roots, control_root_alias, "storage root")
    if control_root_alias != control_schema:
        raise ValueError("Control table storage root must match its schema.")
    validate_relative_path(control["storage_path"])
    control_name = (
        f"`{_lookup(catalogs, control['catalog'], 'catalog')}`."
        f"`{_lookup(schemas, control['schema'], 'schema')}`.`{_identifier(control['table'])}`"
    )
    control_path = f"{control_root.rstrip('/')}/{control['storage_path']}"
    return PipelineDataSettings(
        _lookup(catalogs, selected["target_catalog"], "catalog"),
        schemas,
        volumes,
        roots,
        resolved,
        control_name,
        control_path,
    )


def _section(
    data: Any, section_type: type[SourceLocation | TargetLocation]
) -> dict[str, Any]:
    """Validate section fields and primitive or enum types against a model.

    Args:
        data: Source or target values from pipeline JSON.
        section_type: Dataclass defining the allowed fields and field types.

    Returns:
        The validated field dictionary used to construct the model.
    """
    allowed = {field.name for field in fields(section_type)} - {"resolved_path"}
    _record(data, set(), allowed)
    hints = get_type_hints(section_type)
    for key, value in data.items():
        expected = hints[key]
        if isinstance(expected, type) and issubclass(expected, Enum):
            expected(value)
        elif key == "read_options":
            if not isinstance(value, dict):
                raise ValueError("read_options must be an object.")
        elif type(value) is not expected:
            raise ValueError(f"Configuration field {key} has the wrong type.")
    return data


def _target(
    data: Any, pipeline: str, layer: Layer, settings: PipelineDataSettings
) -> TransformationOutput:
    """Resolve one output table and its optional schema-specific storage path.

    Args:
        data: Target definition from a dataset or transformation config.
        pipeline: Registered pipeline that owns the output.
        layer: Logical layer used to resolve the target schema and root.
        settings: Validated environment-specific data settings.

    Returns:
        Output contract containing its namespace and validated target location.
    """
    target_data = dict(
        _record(
            data,
            {"type", "table_name"},
            {
                "schema",
                "storage_root",
                "storage_path",
                "target_file_size_mb",
                "max_records_per_file",
                "validate_schema_drift",
                "is_full_load",
            },
        )
    )
    kind = TargetType(target_data.pop("type"))
    schema_key = target_data.pop("schema", layer.value)
    if "storage_root" in target_data:
        _identifier(target_data["storage_root"])
    root = target_data.pop("storage_root", None)
    if kind is TargetType.MANAGED:
        if root is not None or "storage_path" in target_data:
            raise ValueError("Managed targets must not specify storage locations.")
    elif "storage_path" not in target_data:
        raise ValueError("External targets require storage_path.")
    target = TargetLocation(table_type=kind, **_section(target_data, TargetLocation))
    _identifier(target.table_name)
    if target.target_file_size_mb <= 0 or target.max_records_per_file <= 0:
        raise ValueError("Target file sizing settings must be positive.")
    if kind is TargetType.EXTERNAL:
        target.resolved_path = settings.external_path(
            layer,
            pipeline,
            target.storage_path,
            schema_key=schema_key,
            storage_root=root,
        )
    return TransformationOutput(settings.namespace(schema_key), target)


def _dataset(
    data: Any, pipeline: str, layer: Layer, settings: PipelineDataSettings
) -> DatasetConfig:
    """Resolve and validate one source-to-target dataset definition.

    Args:
        data: Dataset object from a packaged extract configuration.
        pipeline: Registered pipeline that owns the dataset.
        layer: Logical layer used to resolve the target schema and root.
        settings: Validated environment-specific data settings.

    Returns:
        Dataset configuration with source, target, and control locations resolved.
    """
    data = _record(data, {"id", "source", "target"})
    dataset_id = _identifier(data["id"])
    source_data = dict(
        _record(
            data["source"],
            {"system"},
            {
                "storage_path",
                "table_name",
                "expected_layout",
                "file_format",
                "partition_pattern",
                "partition_column",
                "partition_datetime_format",
                "watermark_column",
                "is_full_snapshot",
                "layout_drift_policy",
                "read_options",
                "read_schema",
            },
        )
    )
    system = _lookup(settings.sources, source_data.pop("system"), "source system")
    if system.source_type is SourceType.UNITY_CATALOG:
        if any(
            key in source_data
            for key in ("storage_path", "file_format", "read_options", "read_schema")
        ):
            raise ValueError("Unity Catalog sources use a table, not file settings.")
        table = _identifier(source_data.get("table_name"))
        if (
            source_data.get("expected_layout", SourceLayout.TABLE_DELTA.value)
            != SourceLayout.TABLE_DELTA.value
        ):
            raise ValueError("Unity Catalog sources require table_delta layout.")
        source_data["expected_layout"] = SourceLayout.TABLE_DELTA
        source = SourceLocation(**_section(source_data, SourceLocation))
        source.table_name = f"{system.location}.`{table}`"
    else:
        if "table_name" in source_data:
            raise ValueError("Storage sources cannot specify a Unity Catalog table.")
        path = source_data.get("storage_path")
        validate_relative_path(path)
        source = SourceLocation(**_section(source_data, SourceLocation))
        if source.expected_layout is SourceLayout.TABLE_DELTA:
            raise ValueError("Storage sources cannot use table_delta layout.")
        if source.file_format not in SUPPORTED_FILE_FORMATS:
            raise ValueError("Unsupported source file_format.")
        source.resolved_path = f"{system.location}/{path}"
    output = _target(data["target"], pipeline, layer, settings)
    target = output.target
    config = DatasetConfig(
        dataset_id,
        source,
        target,
        output.namespace,
        settings.control_table,
        pipeline,
        layer,
        settings.control_table_path,
    )
    validate_dataset_config(config)
    if source.table_name and source.table_name.lower() == config.table_name.lower():
        raise ValueError("A dataset cannot overwrite its own source table.")
    if source.resolved_path and target.resolved_path:
        source_path = source.resolved_path.rstrip("/")
        target_path = target.resolved_path.rstrip("/")
        if (
            source_path == target_path
            or source_path.startswith(target_path + "/")
            or target_path.startswith(source_path + "/")
        ):
            raise ValueError(
                "Source and external target storage locations must not overlap."
            )
    return config


def _validate_targets(targets: list[str], paths: list[str], control_table: str) -> None:
    """Reject duplicate or overlapping outputs and control-table collisions.

    Args:
        targets: Fully qualified target table names, normalized to lowercase.
        paths: Resolved external locations owned by the pipeline.
        control_table: Fully qualified operational control-table name.

    Raises:
        ValueError: If target names or locations conflict.
    """
    if len(set(targets)) != len(targets) or len(set(paths)) != len(paths):
        raise ValueError(
            "Target tables and external locations must be unique within a pipeline."
        )
    if any(
        left.startswith(right + "/") or right.startswith(left + "/")
        for index, left in enumerate(paths)
        for right in paths[index + 1 :]
    ):
        raise ValueError(
            "External target locations must not overlap within a pipeline."
        )
    if control_table.lower() in targets:
        raise ValueError("A pipeline cannot overwrite its control table.")


def _transformation(
    data: dict[str, Any],
    pipeline: str,
    layer: Layer,
    settings: PipelineDataSettings,
    pipeline_folder: str,
) -> TransformationConfiguration:
    """Resolve a pipeline's named inputs, outputs, and local handler contract.

    Args:
        data: Transformation definition from the pipeline's JSON resource.
        pipeline: Registered pipeline identifier.
        layer: Logical layer that owns the transformation.
        settings: Validated environment-specific data settings.
        pipeline_folder: Folder paired with the registered pipeline definition.

    Returns:
        Transformation contract with resolved tables and local handler.
    """
    handler = get_transformation_handler(pipeline, layer, pipeline_folder)
    inputs_data = _record(data["inputs"], set(handler.inputs))
    if handler.generate is not None and (layer is not Layer.BRONZE or inputs_data):
        raise ValueError("Generated examples must be Bronze and have no input tables.")
    if handler.generate is None and not inputs_data:
        raise ValueError("Transformations require at least one input table.")
    outputs_data = _record(data["outputs"], set(handler.outputs))
    inputs = {}
    for name, reference in inputs_data.items():
        _identifier(name)
        reference = _record(reference, {"system", "table_name"})
        system = _lookup(settings.sources, reference["system"], "source system")
        if system.source_type is not SourceType.UNITY_CATALOG:
            raise ValueError("Transformation inputs must be Unity Catalog tables.")
        inputs[name] = f"{system.location}.`{_identifier(reference['table_name'])}`"
    outputs = {}
    for name, reference in outputs_data.items():
        _identifier(name)
        if not isinstance(reference, dict) or "is_full_load" in reference:
            raise ValueError(
                "Transformation outputs use full refresh without is_full_load."
            )
        output = _target(reference, pipeline, layer, settings)
        if output.namespace != settings.namespace(layer):
            raise ValueError(
                "Transformation output schema must match its pipeline layer."
            )
        outputs[name] = output
    targets = [output.table_name.lower() for output in outputs.values()]
    _validate_targets(
        targets,
        [
            output.target.resolved_path
            for output in outputs.values()
            if output.target.resolved_path
        ],
        settings.control_table,
    )
    if set(targets) & {table.lower() for table in inputs.values()}:
        raise ValueError("A transformation cannot overwrite any of its input tables.")
    return TransformationConfiguration(
        inputs,
        outputs,
        handler,
        settings.control_table,
        settings.control_table_path,
    )


def load_configuration(
    pipeline: str, config_key: str, settings: DeploymentSettings
) -> PipelineConfiguration:
    """Resolve one registered pipeline before any Spark work begins.

    Args:
        pipeline: Pipeline identifier bound to the selected configuration key.
        config_key: Registered key for a packaged pipeline JSON resource.
        settings: Selected deployment environment.

    Returns:
        Validated extract datasets or a transformation contract.
    """
    if CONFIG_PIPELINES.get(config_key) != pipeline:
        raise ValueError("Unsupported pipeline/config_key combination.")
    definition = PIPELINE_REGISTRY[config_key]
    data = _document(PIPELINES_PACKAGE, *definition.resource_path)
    operation = Operation(data.get("operation"))
    _record(
        data,
        {"schema_version", "pipeline", "layer", "operation"}
        | ({"inputs", "outputs"} if operation is Operation.TRANSFORM else {"datasets"}),
    )
    if data["pipeline"] != pipeline:
        raise ValueError("Packaged pipeline does not match its registry key.")
    layer = Layer(data["layer"])
    if layer is not definition.layer:
        raise ValueError("Packaged pipeline does not match its registered layer.")
    resolved = load_data_settings(settings.environment)
    if operation is Operation.TRANSFORM:
        return PipelineConfiguration(
            pipeline,
            layer,
            config_key,
            operation,
            transformation=_transformation(
                data, pipeline, layer, resolved, definition.resource_path[1]
            ),
        )
    if not isinstance(data["datasets"], list):
        raise ValueError("datasets must be an ordered JSON array.")
    if (operation is Operation.EXTRACT) != bool(data["datasets"]):
        raise ValueError(
            "Extract pipelines require datasets; no-I/O examples require an empty list."
        )
    datasets = tuple(
        _dataset(item, pipeline, layer, resolved) for item in data["datasets"]
    )
    ids = [dataset.source_name for dataset in datasets]
    targets = [dataset.table_name.lower() for dataset in datasets]
    paths = [
        dataset.target.resolved_path
        for dataset in datasets
        if dataset.target.resolved_path
    ]
    if len(set(ids)) != len(ids):
        raise ValueError("Dataset IDs must be unique within a pipeline.")
    _validate_targets(targets, paths, resolved.control_table)
    return PipelineConfiguration(pipeline, layer, config_key, operation, datasets)
