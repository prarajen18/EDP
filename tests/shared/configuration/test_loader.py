import json
from copy import deepcopy
from dataclasses import fields
from importlib.resources import files
from pathlib import Path

import pytest

from pipelines.bronze.example_order import transformation as bronze_order
from pipelines.bronze.example_user import transformation as bronze_user
from pipelines.gold.example_customer_orders import transformation as gold
from pipelines.silver.example_order import transformation as silver_order
from pipelines.silver.example_user import transformation as silver_user
from shared.configuration import config_loader as configuration
from shared.extract.models import SourceLayout
from shared.configuration import (
    CONFIG_PIPELINES,
    load_configuration,
    load_data_settings,
)
from constants import (
    APPLICATION_CONFIG_FILE,
    CONFIG_PACKAGE,
    CONFIG_SCHEMA_FILE,
    CONFIG_SCHEMA_VERSION,
    DEPLOYMENT_ENVIRONMENTS,
    ENVIRONMENT_CONFIG_FILES,
    FILE_READ_OPTIONS,
    PIPELINES_PACKAGE,
    SUPPORTED_FILE_FORMATS,
    Layer,
    Operation,
    Schema,
    StorageRoot,
    TargetType,
)
from runtime import DeploymentSettings, RunParameters
from shared.transform.handlers import get_transformation_handler

WORKDAY_KEY = "bronze-workday-v2"
WORKDAY_PIPELINE = "workday_extract"
DEV_ENVIRONMENT_CONFIG = ENVIRONMENT_CONFIG_FILES["dev"]
FIXTURES = Path(__file__).parents[2] / "fixtures"
LEGACY_PIPELINES = {
    "bronze-workday-v2": "workday_extract",
    "bronze-example-pipeline-v2": "example_pipeline",
}
EXTRACT_SOURCE_FIXTURES = {
    name: {"type": "storage", "root": "raw", "storage_path": f"ingestionsource/{name}"}
    for name in ("workday", "servicemanager")
}


@pytest.fixture(autouse=True)
def extract_pipeline_fixtures(monkeypatch):
    """Keep exercising generic extract configurations without old examples."""
    original = configuration._read_json
    for key, pipeline in LEGACY_PIPELINES.items():
        monkeypatch.setitem(
            configuration.PIPELINE_REGISTRY,
            key,
            configuration.RegisteredPipeline(
                pipeline, Layer.BRONZE, ("bronze", "fixture", f"{key}.json")
            ),
        )
        monkeypatch.setitem(configuration.CONFIG_PIPELINES, key, pipeline)

    def read_json(package, *path):
        if package == PIPELINES_PACKAGE and path[-1] in {
            f"{key}.json" for key in LEGACY_PIPELINES
        }:
            return json.loads((FIXTURES / path[-1]).read_text())
        data = original(package, *path)
        if package == CONFIG_PACKAGE and path[-1] in ENVIRONMENT_CONFIG_FILES.values():
            data["sources"].update(deepcopy(EXTRACT_SOURCE_FIXTURES))
        return data

    monkeypatch.setattr(configuration, "_read_json", read_json)


def document(name):
    if name.removesuffix(".json") in LEGACY_PIPELINES:
        return json.loads((FIXTURES / name).read_text())
    if name in {
        CONFIG_SCHEMA_FILE,
        APPLICATION_CONFIG_FILE,
        *ENVIRONMENT_CONFIG_FILES.values(),
    }:
        data = json.loads(files(CONFIG_PACKAGE).joinpath(name).read_text())
        if name in ENVIRONMENT_CONFIG_FILES.values():
            data["sources"].update(deepcopy(EXTRACT_SOURCE_FIXTURES))
        return data
    definition = configuration.PIPELINE_REGISTRY[name.removesuffix(".json")]
    return json.loads(
        files(PIPELINES_PACKAGE).joinpath(*definition.resource_path).read_text()
    )


def replace_json(monkeypatch, name, data):
    original = configuration._read_json
    monkeypatch.setattr(
        configuration,
        "_read_json",
        lambda package, *path: data if path[-1] == name else original(package, *path),
    )


def workday(settings):
    return load_configuration(WORKDAY_PIPELINE, WORKDAY_KEY, settings)


def copy_document(key):
    data = document(f"{key}.json")
    data.pop("inputs", None)
    data.pop("outputs", None)
    data.update(
        operation="extract",
        datasets=[document(f"{WORKDAY_KEY}.json")["datasets"][0]],
    )
    return data


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
@pytest.mark.parametrize("key,pipeline", CONFIG_PIPELINES.items())
def test_all_pipelines_resolve_in_each_environment(environment, key, pipeline):
    config = load_configuration(pipeline, key, DeploymentSettings(environment))
    expected = document(ENVIRONMENT_CONFIG_FILES[environment])
    application = document(APPLICATION_CONFIG_FILE)
    assert config.pipeline == pipeline
    if config.operation is Operation.TRANSFORM:
        contract = config.transformation
        assert contract is not None
        assert all(
            table.startswith(f"`{expected['catalogs']['product']}`.")
            for table in contract.inputs.values()
        )
        assert all(
            output.namespace
            == f"`{expected['catalogs']['product']}`.`{application['schemas'][config.layer]}`"
            for output in contract.outputs.values()
        )
        assert contract.control_table == (
            f"`{expected['catalogs']['product']}`.`raw`.`pipeline_load_control`"
        )
        assert contract.control_table_path == (
            f"{expected['storage_roots']['raw']}/control/pipeline_load_control"
        )
        for output in contract.outputs.values():
            storage_key = "raw" if config.layer is Layer.BRONZE else "defined"
            assert output.target.table_type is TargetType.EXTERNAL
            assert output.target.resolved_path == (
                f"{expected['storage_roots'][storage_key]}/{config.layer}/"
                f"{pipeline}/{output.target.storage_path}"
            )
        return
    assert config.datasets
    for dataset in config.datasets:
        assert dataset.pipeline_id == pipeline
        assert dataset.layer is config.layer
        assert (
            dataset.namespace
            == f"`{expected['catalogs']['product']}`.`{application['schemas'][config.layer]}`"
        )
        assert dataset.source.table_name or dataset.source.resolved_path
        assert (
            dataset.control_table == f"`{expected['catalogs']['product']}`."
            f"`{application['schemas']['raw']}`.`pipeline_load_control`"
        )
        assert dataset.control_table_path == (
            f"{expected['storage_roots']['raw']}/control/pipeline_load_control"
        )
        if dataset.target.table_type is TargetType.MANAGED:
            assert dataset.target.resolved_path == ""
        else:
            storage_key = "raw" if config.layer is Layer.BRONZE else "defined"
            assert dataset.target.resolved_path == (
                f"{expected['storage_roots'][storage_key]}/{config.layer}/"
                f"{pipeline}/{dataset.target.storage_path}"
            )


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
def test_logical_layers_resolve_to_the_supplied_platform_schemas(environment):
    settings = load_data_settings(environment)
    assert {
        layer: settings.namespace(layer).rsplit(".", 1)[-1].strip("`")
        for layer in Layer
    } == {
        Layer.BRONZE: "raw",
        Layer.SILVER: "defined",
        Layer.GOLD: "defined",
    }


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
def test_example_data_flow_resolves_to_expected_tables(environment):
    settings = DeploymentSettings(environment)
    catalog = f"`edl_adherence_adp_{environment}`"
    expected = {
        "bronze-example-order-v2": (
            {},
            {"orders": f"{catalog}.`raw`.`product_orders`"},
        ),
        "bronze-example-user-v2": ({}, {"users": f"{catalog}.`raw`.`product_users`"}),
        "silver-example-order-v2": (
            {"orders": f"{catalog}.`raw`.`product_orders`"},
            {"orders": f"{catalog}.`defined`.`silver_product_orders`"},
        ),
        "silver-example-user-v2": (
            {"users": f"{catalog}.`raw`.`product_users`"},
            {"users": f"{catalog}.`defined`.`silver_product_users`"},
        ),
        "gold-example-customer-orders-v2": (
            {
                "orders": f"{catalog}.`defined`.`silver_product_orders`",
                "users": f"{catalog}.`defined`.`silver_product_users`",
            },
            {"customer_orders": f"{catalog}.`defined`.`gold_customer_orders`"},
        ),
    }
    for key, (inputs, outputs) in expected.items():
        contract = load_configuration(
            CONFIG_PIPELINES[key], key, settings
        ).transformation
        assert contract is not None
        assert contract.inputs == inputs
        assert {
            name: output.table_name for name, output in contract.outputs.items()
        } == outputs


@pytest.mark.parametrize(
    "key,handler",
    [
        ("bronze-example-order-v2", bronze_order.HANDLER),
        ("bronze-example-user-v2", bronze_user.HANDLER),
        ("silver-example-order-v2", silver_order.HANDLER),
        ("silver-example-user-v2", silver_user.HANDLER),
        ("gold-example-customer-orders-v2", gold.HANDLER),
    ],
)
def test_packaged_transformations_resolve_their_registered_handler(
    settings, key, handler
):
    transformation = load_configuration(
        CONFIG_PIPELINES[key], key, settings
    ).transformation
    assert transformation is not None
    assert transformation.handler is handler


def test_multiple_configuration_keys_use_the_same_folder_handler(settings, monkeypatch):
    key = "bronze-example-order-v2"
    alternate_key = "bronze-example-order-alternate-v2"
    definition = configuration.PIPELINE_REGISTRY[key]
    monkeypatch.setitem(
        configuration.PIPELINE_REGISTRY,
        alternate_key,
        configuration.RegisteredPipeline(
            definition.pipeline,
            definition.layer,
            (*definition.resource_path[:2], f"{alternate_key}.json"),
        ),
    )
    monkeypatch.setitem(
        configuration.CONFIG_PIPELINES, alternate_key, definition.pipeline
    )
    replace_json(monkeypatch, f"{alternate_key}.json", document(f"{key}.json"))
    transformation = load_configuration(
        definition.pipeline, alternate_key, settings
    ).transformation
    assert transformation is not None
    assert transformation.handler is bronze_order.HANDLER


def test_unregistered_pipeline_does_not_import_its_transformation(
    settings, monkeypatch, tmp_path
):
    key = "unregistered-v2"
    pipeline = "unregistered"
    package = tmp_path / pipeline
    package.mkdir()
    (package / "__init__.py").write_text("")
    marker = tmp_path / "imported"
    (package / "transformation.py").write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
    )
    import pipelines.bronze as bronze

    monkeypatch.setattr(bronze, "__path__", [str(tmp_path)])
    monkeypatch.setitem(
        configuration.PIPELINE_REGISTRY,
        key,
        configuration.RegisteredPipeline(
            pipeline, Layer.BRONZE, ("bronze", pipeline, f"{key}.json")
        ),
    )
    monkeypatch.setitem(configuration.CONFIG_PIPELINES, key, pipeline)
    data = document("bronze-example-order-v2.json")
    data["pipeline"] = pipeline
    replace_json(monkeypatch, f"{key}.json", data)

    with pytest.raises(ValueError, match="No transformation handler registered"):
        load_configuration(pipeline, key, settings)
    assert not marker.exists()


@pytest.mark.parametrize("folder", ["../example_order", "example_order.transformation"])
def test_module_like_folder_names_are_not_registered(folder):
    with pytest.raises(ValueError, match="No transformation handler registered"):
        get_transformation_handler("pipeline", Layer.BRONZE, folder)


@pytest.mark.parametrize("missing", [False, True])
def test_invalid_or_missing_handler_is_rejected(monkeypatch, missing):
    if missing:
        monkeypatch.delattr(bronze_order, "HANDLER")
    else:
        monkeypatch.setattr(bronze_order, "HANDLER", object())
    with pytest.raises(ValueError, match="No valid transformation handler"):
        get_transformation_handler("pipeline", Layer.BRONZE, "example_order")


def test_empty_transformation_inputs_are_only_allowed_for_registered_generators(
    settings, monkeypatch
):
    data = document("silver-example-order-v2.json")
    data["inputs"] = {}
    replace_json(monkeypatch, "silver-example-order-v2.json", data)
    with pytest.raises(ValueError):
        load_configuration("silver_example_order", "silver-example-order-v2", settings)


@pytest.mark.parametrize(
    "environment,catalog",
    [
        ("dev", "edl_adherence_adp_dev"),
        ("test", "edl_adherence_adp_test"),
        ("prod", "edl_adherence_adp_prod"),
    ],
)
def test_environment_settings_include_example_catalog_schemas_and_raw_volume(
    environment, catalog
):
    settings = load_data_settings(environment)

    assert settings.target_catalog == catalog
    assert settings.schemas == {
        "bronze": "raw",
        "silver": "defined",
        "gold": "defined",
        "raw": "raw",
        "defined": "defined",
    }
    assert settings.volumes == {"raw": "edlunityfiles"}
    assert settings.sources["product_bronze"].location == (f"`{catalog}`.`raw`")
    assert settings.sources["product_silver"].location == (f"`{catalog}`.`defined`")
    assert settings.control_table == f"`{catalog}`.`raw`.`pipeline_load_control`"
    assert settings.control_table_path == (
        f"abfss://adherence-adp@edlcoreraweu{environment}0001"
        ".dfs.core.windows.net/control/pipeline_load_control"
    )


def test_application_config_without_volume_alias_remains_supported(monkeypatch):
    data = document(APPLICATION_CONFIG_FILE)
    del data["volumes"]
    replace_json(monkeypatch, APPLICATION_CONFIG_FILE, data)

    assert load_data_settings("dev").volumes == {}


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
def test_shared_schema_and_volume_changes_apply_to_every_environment(
    environment, monkeypatch
):
    application = document(APPLICATION_CONFIG_FILE)
    application["volumes"]["raw"] = "shared_raw_files"
    replace_json(monkeypatch, APPLICATION_CONFIG_FILE, application)

    settings = load_data_settings(environment)

    assert settings.schemas == application["schemas"]
    assert settings.volumes == {"raw": "shared_raw_files"}
    assert settings.sources["product_bronze"].location == (
        f"`edl_adherence_adp_{environment}`.`raw`"
    )


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
@pytest.mark.parametrize("field", ["schemas", "volumes"])
def test_environment_files_cannot_override_application_structure(
    environment, field, monkeypatch
):
    filename = ENVIRONMENT_CONFIG_FILES[environment]
    data = document(filename)
    data[field] = document(APPLICATION_CONFIG_FILE)[field]
    replace_json(monkeypatch, filename, data)

    with pytest.raises(ValueError, match="unknown or missing fields"):
        load_data_settings(environment)


@pytest.mark.parametrize(
    "change",
    [
        "missing_layer",
        "wrong_layer_schema",
        "extra_schema",
        "invalid_volume",
        "wrong_version",
        "extra_field",
    ],
)
def test_invalid_application_configuration_is_rejected(monkeypatch, change):
    data = document(APPLICATION_CONFIG_FILE)
    if change == "missing_layer":
        del data["schemas"]["silver"]
    elif change == "wrong_layer_schema":
        data["schemas"]["silver"] = "raw"
    elif change == "extra_schema":
        data["schemas"]["intermediate"] = "intermediate"
    elif change == "invalid_volume":
        data["volumes"]["raw"] = "not a valid volume"
    elif change == "wrong_version":
        data["schema_version"] = 1
    else:
        data["environment"] = "dev"
    replace_json(monkeypatch, APPLICATION_CONFIG_FILE, data)

    with pytest.raises(ValueError):
        load_data_settings("dev")


def test_missing_application_file_has_no_fallback(monkeypatch, tmp_path):
    filename = DEV_ENVIRONMENT_CONFIG
    (tmp_path / filename).write_text(json.dumps(document(filename)))
    monkeypatch.setattr(configuration, "files", lambda _: tmp_path)

    with pytest.raises(FileNotFoundError, match="application-v2"):
        load_data_settings("dev")


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
def test_environment_loads_only_its_own_file_and_shared_application_config(
    environment, monkeypatch, tmp_path
):
    filename = f"environment-{environment}-v2.json"
    expected = document(filename)
    (tmp_path / filename).write_text(json.dumps(expected))
    application = document(APPLICATION_CONFIG_FILE)
    (tmp_path / APPLICATION_CONFIG_FILE).write_text(json.dumps(application))
    monkeypatch.setattr(configuration, "files", lambda _: tmp_path)

    settings = load_data_settings(environment)

    assert settings.target_catalog == expected["catalogs"]["product"]
    assert settings.storage_roots == expected["storage_roots"]
    assert settings.schemas == application["schemas"]
    assert settings.volumes == application["volumes"]


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
def test_missing_environment_file_does_not_fall_back(
    environment, monkeypatch, tmp_path
):
    (tmp_path / APPLICATION_CONFIG_FILE).write_text(
        json.dumps(document(APPLICATION_CONFIG_FILE))
    )
    for other in DEPLOYMENT_ENVIRONMENTS:
        if other != environment:
            filename = ENVIRONMENT_CONFIG_FILES[other]
            (tmp_path / filename).write_text(json.dumps(document(filename)))
    monkeypatch.setattr(configuration, "files", lambda _: tmp_path)

    with pytest.raises(FileNotFoundError, match=f"environment-{environment}-v2"):
        load_data_settings(environment)


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
def test_environment_file_must_identify_the_selected_environment(
    environment, monkeypatch
):
    filename = ENVIRONMENT_CONFIG_FILES[environment]
    data = document(filename)
    data["environment"] = "test" if environment == "dev" else "dev"
    replace_json(monkeypatch, filename, data)

    with pytest.raises(ValueError, match="must match the selected environment"):
        load_data_settings(environment)


@pytest.mark.parametrize(
    "key,expected_tables",
    [
        ("bronze-example-order-v2", {"product_orders"}),
        ("bronze-example-user-v2", {"product_users"}),
        ("silver-example-order-v2", {"silver_product_orders"}),
        ("silver-example-user-v2", {"silver_product_users"}),
        ("gold-example-customer-orders-v2", {"gold_customer_orders"}),
    ],
)
def test_packaged_product_tables_follow_the_catalog_naming_convention(
    key, expected_tables
):
    pipeline = CONFIG_PIPELINES[key]
    config = load_configuration(pipeline, key, DeploymentSettings("dev"))
    outputs = (
        config.transformation.outputs.values()
        if config.transformation is not None
        else config.datasets
    )
    assert {output.target.table_name for output in outputs} == expected_tables
    for table_name in expected_tables:
        assert table_name == table_name.lower()
        assert table_name[0].isalpha()
        assert all(character.isalnum() or character == "_" for character in table_name)
        if config.layer is Layer.SILVER:
            assert table_name.startswith("silver_")
        elif config.layer is Layer.GOLD:
            assert table_name.startswith("gold_")
        else:
            assert not table_name.startswith(("silver_", "gold_"))


def test_one_pipeline_extracts_multiple_datasets_from_one_source(settings):
    config = workday(settings)
    assert config.layer is Layer.BRONZE
    assert [dataset.source_name for dataset in config.datasets] == [
        "supervisory_orgs",
        "cost_centers",
    ]
    assert len({dataset.table_name for dataset in config.datasets}) == 2
    assert all(
        "/workday/" in dataset.source.resolved_path for dataset in config.datasets
    )


def test_csv_source_has_explicit_reader_options_and_schema(settings):
    config = load_configuration(
        "example_pipeline", "bronze-example-pipeline-v2", settings
    )
    source = config.datasets[0].source
    assert source.file_format == "csv"
    assert source.read_options == {"header": True, "delimiter": ";", "mode": "FAILFAST"}
    assert source.read_schema.startswith("person_id STRING")
    assert config.datasets[0].target.table_type is TargetType.EXTERNAL


def test_unity_catalog_sources_resolve_by_name_not_storage_path(settings, monkeypatch):
    data = copy_document(WORKDAY_KEY)
    data["datasets"][0]["source"] = {
        "system": "product_bronze",
        "table_name": "orders",
    }
    replace_json(monkeypatch, f"{WORKDAY_KEY}.json", data)
    config = workday(settings)
    source = config.datasets[0].source
    assert source.expected_layout is SourceLayout.TABLE_DELTA
    assert source.table_name == (
        f"`edl_adherence_adp_{settings.environment}`.`raw`.`orders`"
    )
    assert source.resolved_path == ""
    source = load_data_settings(settings.environment).sources["product_bronze"]
    assert source.location == f"`edl_adherence_adp_{settings.environment}`.`raw`"


@pytest.mark.parametrize("target_type", TargetType)
@pytest.mark.parametrize("source_type", ["files", "table"])
def test_bronze_extract_accepts_both_sources_and_destinations(
    settings, monkeypatch, target_type, source_type
):
    key = WORKDAY_KEY
    data = copy_document(key)
    dataset = data["datasets"][0]
    if source_type == "table":
        dataset["source"] = {"system": "product_bronze", "table_name": "orders"}
    dataset["target"] = {"type": target_type.value, "table_name": "example_target"}
    if target_type is TargetType.EXTERNAL:
        dataset["target"].update(storage_path="example_target")
    replace_json(monkeypatch, f"{key}.json", data)
    (result,) = load_configuration(data["pipeline"], key, settings).datasets
    assert result.layer is Layer.BRONZE
    assert result.target.table_type is target_type
    schemas = load_data_settings(settings.environment).schemas
    assert result.table_name.endswith(f".`{schemas[Layer.BRONZE]}`.`example_target`")


@pytest.mark.parametrize(
    "key", ["../bronze-workday-v2", "/tmp/config.json", '{"pipeline":"x"}', "missing"]
)
def test_configuration_key_is_not_a_path_or_payload(settings, key):
    with pytest.raises(ValueError, match="Unsupported pipeline/config_key"):
        load_configuration(WORKDAY_PIPELINE, key, settings)


def test_pipeline_id_is_not_a_layer_and_is_bound_to_its_config(settings):
    with pytest.raises(ValueError):
        load_configuration("bronze", WORKDAY_KEY, settings)
    with pytest.raises(ValueError):
        load_configuration("unknown_pipeline", WORKDAY_KEY, settings)


@pytest.mark.parametrize(
    "change",
    [
        "duplicate_id",
        "duplicate_table",
        "duplicate_path",
        "unknown_system",
        "unknown_schema",
        "unknown_root",
        "managed_path",
        "external_no_path",
        "secret_option",
        "invalid_type",
        "empty",
        "wrong_version",
        "self_copy",
        "table_with_file_options",
    ],
)
def test_invalid_pipeline_definitions_fail_before_execution(
    settings, monkeypatch, change
):
    data = document(f"{WORKDAY_KEY}.json")
    first, second = data["datasets"]
    if change == "duplicate_id":
        second["id"] = first["id"]
    elif change == "duplicate_table":
        second["target"]["table_name"] = first["target"]["table_name"].upper()
    elif change == "duplicate_path":
        for dataset in data["datasets"]:
            dataset["target"].update(type="external", storage_path="same/path")
    elif change == "unknown_system":
        first["source"]["system"] = "missing"
    elif change == "unknown_schema":
        first["target"]["schema"] = "missing"
    elif change == "unknown_root":
        first["target"].update(
            type="external", storage_root="missing", storage_path="data"
        )
    elif change == "managed_path":
        first["target"]["storage_path"] = "not_allowed"
    elif change == "external_no_path":
        first["target"]["type"] = "external"
    elif change == "secret_option":
        first["source"]["read_options"] = {"fs.azure.account.key": "not-a-secret"}
    elif change == "invalid_type":
        first["source"]["is_full_snapshot"] = "false"
    elif change == "empty":
        data["datasets"] = []
    elif change == "wrong_version":
        data["schema_version"] = 0
    elif change == "self_copy":
        first["source"] = {
            "system": "product_bronze",
            "table_name": first["target"]["table_name"],
        }
    else:
        first["source"] = {
            "system": "product_bronze",
            "table_name": "orders",
            "read_options": {"header": True},
        }
    replace_json(monkeypatch, f"{WORKDAY_KEY}.json", data)
    with pytest.raises(ValueError):
        workday(settings)


def test_dataset_cannot_overwrite_the_control_table(settings, monkeypatch):
    data = document(f"{WORKDAY_KEY}.json")
    data["datasets"][0]["target"].update(
        schema="raw", table_name="pipeline_load_control"
    )
    replace_json(monkeypatch, f"{WORKDAY_KEY}.json", data)
    with pytest.raises(ValueError, match="control table"):
        workday(settings)


@pytest.mark.parametrize(
    "change",
    [
        "missing_env",
        "wrong_version",
        "missing_catalog",
        "secret_url",
        "bad_source",
        "invalid_control",
        "invalid_control_path",
        "control_storage_mismatch",
    ],
)
def test_invalid_environment_configuration_has_no_fallback(monkeypatch, change):
    selected = document(DEV_ENVIRONMENT_CONFIG)
    if change == "missing_env":
        del selected["environment"]
    elif change == "wrong_version":
        selected["schema_version"] = 0
    elif change == "missing_catalog":
        selected["target_catalog"] = "missing"
    elif change == "secret_url":
        selected["storage_roots"]["raw"] += "?sig=not-a-secret"
    elif change == "bad_source":
        selected["sources"]["workday"]["root"] = "missing"
    elif change == "invalid_control":
        selected["control_table"]["table"] = "bad;name"
    elif change == "invalid_control_path":
        selected["control_table"]["storage_path"] = "../outside"
    else:
        selected["control_table"]["storage_root"] = "defined"
    replace_json(monkeypatch, DEV_ENVIRONMENT_CONFIG, selected)
    with pytest.raises(ValueError):
        load_data_settings("dev")


@pytest.mark.parametrize("environment", ["staging", "../dev", ""])
def test_unknown_environment_is_rejected(environment):
    with pytest.raises(ValueError):
        load_data_settings(environment)


def test_no_io_mode_must_be_explicit_and_empty(settings, monkeypatch):
    data = document(f"{WORKDAY_KEY}.json")
    data.update(operation="no_io_example", datasets=[])
    replace_json(monkeypatch, f"{WORKDAY_KEY}.json", data)
    assert workday(settings).operation is Operation.NO_IO_EXAMPLE


def test_watermark_window_cannot_overwrite_the_full_table(settings):
    from shared.extract.models import validate_dataset_config

    dataset = workday(settings).datasets[0]
    dataset.source.watermark_column = "updated_at"
    dataset.source.is_full_snapshot = False
    dataset.target.is_full_load = True
    with pytest.raises(ValueError, match="cannot overwrite"):
        validate_dataset_config(dataset)


def test_schema_and_runtime_choices_remain_in_sync():
    schema = document(CONFIG_SCHEMA_FILE)
    assert CONFIG_SCHEMA_VERSION == 2
    assert CONFIG_SCHEMA_FILE == "schema-v2.json"
    assert schema["properties"]["schema_version"]["const"] == CONFIG_SCHEMA_VERSION
    assert "volumes" in schema["$defs"]["application_config"]["properties"]
    assert set(schema["properties"]["layer"]["enum"]) == set(Layer)
    assert set(schema["properties"]["operation"]["enum"]) == set(Operation)
    assert set(schema["$defs"]["source"]["properties"]["expected_layout"]["enum"]) == {
        layout.value for layout in SourceLayout
    }
    assert set(schema["$defs"]["source"]["properties"]["file_format"]["enum"]) == set(
        SUPPORTED_FILE_FORMATS
    )
    assert set(schema["$defs"]["target"]["properties"]["type"]["enum"]) == set(
        TargetType
    )
    assert (
        set(schema["$defs"]["read_options"]["propertyNames"]["enum"])
        == FILE_READ_OPTIONS
    )
    assert {field.name for field in fields(DeploymentSettings)} == {"environment"}


def test_registry_is_derived_from_packaged_definitions():
    expected = {}
    root = files(PIPELINES_PACKAGE)
    for layer in Layer:
        for pipeline in root.joinpath(layer.value).iterdir():
            if pipeline.is_dir() and not pipeline.name.startswith("__"):
                for resource in pipeline.iterdir():
                    if resource.name.endswith(".json"):
                        data = json.loads(resource.read_text())
                        assert data["layer"] == layer.value
                        expected[resource.name.removesuffix(".json")] = data["pipeline"]
    assert {
        key: pipeline
        for key, pipeline in CONFIG_PIPELINES.items()
        if key not in LEGACY_PIPELINES
    } == expected
    assert all(key.endswith("-v2") for key in CONFIG_PIPELINES)


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
def test_packaged_pipelines_have_distinct_target_ownership(environment):
    owners = {}
    for key, pipeline in CONFIG_PIPELINES.items():
        config = load_configuration(pipeline, key, DeploymentSettings(environment))
        outputs = (
            config.transformation.outputs.values()
            if config.transformation is not None
            else config.datasets
        )
        for output in outputs:
            owner = owners.setdefault(output.table_name.lower(), pipeline)
            assert owner == pipeline, f"Multiple pipelines own {output.table_name}"


def test_external_paths_preserve_case_sensitivity(settings, monkeypatch):
    data = document(f"{WORKDAY_KEY}.json")
    for dataset, path in zip(data["datasets"], ("Case", "case")):
        dataset["target"].update(type="external", storage_path=path)
    replace_json(monkeypatch, f"{WORKDAY_KEY}.json", data)
    assert len(workday(settings).datasets) == 2


def test_nested_external_target_paths_are_rejected(settings, monkeypatch):
    data = document(f"{WORKDAY_KEY}.json")
    for dataset, path in zip(data["datasets"], ("data", "data/child")):
        dataset["target"].update(type="external", storage_path=path)
    replace_json(monkeypatch, f"{WORKDAY_KEY}.json", data)
    with pytest.raises(ValueError, match="must not overlap"):
        workday(settings)


def test_external_target_cannot_overwrite_source_storage(settings, monkeypatch):
    environment = document(DEV_ENVIRONMENT_CONFIG)
    environment["sources"]["workday"]["storage_path"] = "bronze/workday_extract"
    replace_json(monkeypatch, DEV_ENVIRONMENT_CONFIG, environment)
    data = document(f"{WORKDAY_KEY}.json")
    data["datasets"][0]["target"].update(
        type="external", storage_path="supervisory_orgs"
    )
    replace_json(monkeypatch, f"{WORKDAY_KEY}.json", data)
    with pytest.raises(ValueError, match="must not overlap"):
        workday(settings)


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
def test_external_targets_use_exact_environment_and_segregated_paths(
    environment, monkeypatch
):
    settings = load_data_settings(environment)
    for layer, root, account in (
        (Layer.BRONZE, StorageRoot.RAW, "raw"),
        (Layer.SILVER, StorageRoot.DEFINED, "std"),
        (Layer.GOLD, StorageRoot.DEFINED, "std"),
    ):
        expected_root = (
            f"abfss://adherence-adp@edlcore{account}eu{environment}0001"
            ".dfs.core.windows.net"
        )
        expected = f"{expected_root}/{layer}/example_pipeline/orders/current"
        assert settings.storage_path(root, "orders/current") == (
            f"{expected_root}/orders/current"
        )
        assert settings.external_path(layer, "example_pipeline", "orders/current") == (
            expected
        )
        assert (
            settings.external_path(
                layer,
                "example_pipeline",
                "orders/current",
                storage_root=root,
            )
            == expected
        )

    key = WORKDAY_KEY
    data = copy_document(key)
    target = data["datasets"][0]["target"]
    target.update(type="external", storage_path="orders/current")
    replace_json(monkeypatch, f"{key}.json", data)
    (dataset,) = load_configuration(
        data["pipeline"], key, DeploymentSettings(environment)
    ).datasets
    expected_bronze = settings.storage_path(
        StorageRoot.RAW, f"bronze/{data['pipeline']}/orders/current"
    )
    assert dataset.target.resolved_path == expected_bronze
    target.update(storage_root=StorageRoot.RAW, schema=Layer.BRONZE)
    (explicit_dataset,) = load_configuration(
        data["pipeline"], key, DeploymentSettings(environment)
    ).datasets
    assert explicit_dataset.target.resolved_path == expected_bronze
    assert settings.sources["workday"].location == (
        f"abfss://adherence-adp@edlcoreraweu{environment}0001"
        ".dfs.core.windows.net/ingestionsource/workday"
    )


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
def test_shared_table_helper_resolves_schema_and_layer_aliases(environment):
    settings = load_data_settings(environment)
    for alias in (Schema.DEFINED, Layer.SILVER, Layer.GOLD):
        assert settings.table_name(alias, "silver_orders") == (
            f"`edl_adherence_adp_{environment}`.`defined`.`silver_orders`"
        )
    assert settings.table_name(Schema.RAW, "pipeline_load_control") == (
        settings.control_table
    )
    assert settings.storage_path(StorageRoot.RAW, "control/pipeline_load_control") == (
        settings.control_table_path
    )
    with pytest.raises(ValueError, match="Unknown schema"):
        settings.table_name("missing", "orders")
    with pytest.raises(ValueError, match="identifiers"):
        settings.table_name(Schema.RAW, "raw.orders")


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/absolute",
        "../parent",
        "orders/../data",
        "a//b",
        "abfss://other@account/data",
        "a?sig=secret",
        "a%2fb",
        "a\\b",
    ],
)
def test_storage_helpers_reject_unsafe_relative_paths(path):
    settings = load_data_settings("dev")
    with pytest.raises(ValueError, match="relative"):
        settings.storage_path(StorageRoot.RAW, path)
    with pytest.raises(ValueError, match="relative"):
        settings.external_path(Layer.BRONZE, WORKDAY_PIPELINE, path)


def test_storage_helpers_reject_unknown_root_layer_and_invalid_pipeline():
    settings = load_data_settings("dev")
    with pytest.raises(ValueError, match="Unknown storage root"):
        settings.storage_path("landing", "orders")
    with pytest.raises(ValueError):
        settings.external_path("intermediate", WORKDAY_PIPELINE, "orders")
    with pytest.raises(ValueError, match="identifiers"):
        settings.external_path(Layer.BRONZE, "../pipeline", "orders")


@pytest.mark.parametrize(
    "override",
    [
        {"schema": "defined"},
        {"schema": "intermediate"},
        {"storage_root": "defined"},
        {"storage_root": "external"},
        {"storage_root": None},
    ],
)
def test_external_targets_reject_cross_layer_or_invalid_overrides(
    settings, monkeypatch, override
):
    key = WORKDAY_KEY
    data = copy_document(key)
    data["datasets"][0]["target"].update(
        type="external", storage_path="orders", **override
    )
    replace_json(monkeypatch, f"{key}.json", data)
    with pytest.raises(ValueError):
        load_configuration(data["pipeline"], key, settings)


@pytest.mark.parametrize("environment", DEPLOYMENT_ENVIRONMENTS)
@pytest.mark.parametrize(
    "change",
    [
        "other_account",
        "cross_environment",
        "other_container",
        "swapped_tiers",
        "extra_root",
        "missing_root",
        "root_subfolder",
    ],
)
def test_environment_rejects_unapproved_storage_mapping(
    environment, change, monkeypatch
):
    selected = document(ENVIRONMENT_CONFIG_FILES[environment])
    roots = selected["storage_roots"]
    if change == "other_account":
        roots["raw"] = "abfss://adherence-adp@otheraccount.dfs.core.windows.net"
    elif change == "cross_environment":
        other = "test" if environment == "dev" else "dev"
        roots["raw"] = document(ENVIRONMENT_CONFIG_FILES[other])["storage_roots"]["raw"]
    elif change == "other_container":
        roots["raw"] = roots["raw"].replace("adherence-adp@", "other@")
    elif change == "swapped_tiers":
        roots["raw"], roots["defined"] = roots["defined"], roots["raw"]
    elif change == "extra_root":
        roots["extra"] = roots["raw"]
    elif change == "missing_root":
        del roots["defined"]
    else:
        roots["raw"] += "/subfolder"
    replace_json(monkeypatch, ENVIRONMENT_CONFIG_FILES[environment], selected)
    with pytest.raises(ValueError):
        load_data_settings(environment)


def test_new_pipeline_does_not_require_a_new_enum_member(monkeypatch, tmp_path):
    directory = tmp_path / "silver" / "new_pipeline"
    directory.mkdir(parents=True)
    (directory / "new-pipeline-v2.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "pipeline": "new_pipeline",
                "layer": "silver",
                "operation": "no_io_example",
                "datasets": [],
            }
        )
    )
    monkeypatch.setattr(configuration, "files", lambda _: tmp_path)
    result = configuration._pipeline_registry()
    assert result["new-pipeline-v2"].pipeline == "new_pipeline"
    assert result["new-pipeline-v2"].resource_path == (
        "silver",
        "new_pipeline",
        "new-pipeline-v2.json",
    )


def test_one_product_can_have_multiple_named_gold_pipelines(monkeypatch, tmp_path):
    for pipeline in ("orders", "customers"):
        directory = tmp_path / "gold" / pipeline
        directory.mkdir(parents=True)
        (directory / f"gold-{pipeline}-v2.json").write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "pipeline": f"{pipeline}_delivery",
                    "layer": "gold",
                    "operation": "no_io_example",
                    "datasets": [],
                }
            )
        )
    monkeypatch.setattr(configuration, "files", lambda _: tmp_path)
    registry = configuration._pipeline_registry()
    assert {definition.pipeline for definition in registry.values()} == {
        "orders_delivery",
        "customers_delivery",
    }
    assert all(definition.layer is Layer.GOLD for definition in registry.values())


def test_configured_layer_must_match_its_folder(monkeypatch, tmp_path):
    directory = tmp_path / "bronze" / "orders"
    directory.mkdir(parents=True)
    (directory / "orders-v2.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "pipeline": "orders",
                "layer": "gold",
                "operation": "no_io_example",
                "datasets": [],
            }
        )
    )
    monkeypatch.setattr(configuration, "files", lambda _: tmp_path)
    with pytest.raises(ValueError, match="does not match its layer folder"):
        configuration._pipeline_registry()


def test_configuration_keys_are_unique_across_pipeline_folders(monkeypatch, tmp_path):
    for name in ("first", "second"):
        directory = tmp_path / "gold" / name
        directory.mkdir(parents=True)
        (directory / "duplicate-v2.json").write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "pipeline": name,
                    "layer": "gold",
                    "operation": "no_io_example",
                    "datasets": [],
                }
            )
        )
    monkeypatch.setattr(configuration, "files", lambda _: tmp_path)
    with pytest.raises(ValueError, match="Duplicate packaged configuration key"):
        configuration._pipeline_registry()


@pytest.mark.parametrize("location", ["root", "layer", "unsupported_layer"])
def test_misplaced_pipeline_configuration_fails_explicitly(
    monkeypatch, tmp_path, location
):
    if location == "root":
        directory = tmp_path
    elif location == "layer":
        directory = tmp_path / "gold"
        directory.mkdir()
    else:
        directory = tmp_path / "unsupported_layer" / "orders"
        directory.mkdir(parents=True)
    (directory / "orders-v2.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "pipeline": "orders",
                "layer": "gold",
                "operation": "no_io_example",
                "datasets": [],
            }
        )
    )
    monkeypatch.setattr(configuration, "files", lambda _: tmp_path)
    with pytest.raises(ValueError):
        configuration._pipeline_registry()


@pytest.mark.parametrize(
    "start,end,batch",
    [
        ("2026-11-25", "2026-11-26", "batch"),
        ("2026-11-26T00:00:00Z", "2026-11-25T00:00:00Z", "batch"),
        ("2026-11-25T00:00:00Z", "2026-11-25T00:00:00Z", "batch"),
        ("2026-11-25T00:00:00Z", "2026-11-26T00:00:00Z", "../escape"),
    ],
)
def test_invalid_run_inputs_fail(start, end, batch):
    with pytest.raises(ValueError):
        RunParameters.from_strings(start, end, batch)
