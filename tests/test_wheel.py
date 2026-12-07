import subprocess
import sys
import tomllib
from email.parser import Parser
from pathlib import Path
from runpy import run_path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def wheel():
    subprocess.run([sys.executable, str(ROOT / "build_wheel.py")], check=True)
    wheels = list((ROOT / "dist").glob("example_data_product-*.whl"))
    assert len(wheels) == 1
    return wheels[0]


def test_wheel_contains_code_configuration_schema_and_entrypoint(wheel):
    with ZipFile(wheel) as wheel_contents:
        names = wheel_contents.namelist()
        assert {"main.py", "runtime.py", "constants.py"} <= set(names)
        assert "shared/extract/extractor.py" in names
        assert "shared/transform/runner.py" in names
        assert not any(
            name.startswith(
                (
                    "pipelines/bronze/workday/",
                    "pipelines/bronze/example_pipeline/",
                    "pipelines/silver/orders/",
                    "pipelines/gold/orders/",
                )
            )
            for name in names
        )
        assert "shared/configuration/schema-v2.json" in names
        assert "shared/configuration/application-v2.json" in names
        assert "shared/load/__init__.py" in names
        assert "shared/load/load.py" in names
        assert "shared/transform/runner.py" in names
        assert "pipelines/bronze/example_order/bronze-example-order-v2.json" in names
        for environment in ("dev", "test", "prod"):
            assert f"shared/configuration/environment-{environment}-v2.json" in names
        assert not any(name.startswith("example_data_product/") for name in names)
        assert not any(
            name.startswith(("airflow/", "tests/", "pyspark/")) for name in names
        )
        metadata_name = next(
            name for name in names if name.endswith(".dist-info/METADATA")
        )
        metadata = Parser().parsestr(wheel_contents.read(metadata_name).decode())
        project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
        assert metadata["Name"] == project["name"]
        assert metadata["Version"] == project["version"]
        assert set(metadata["Requires-Python"].split(",")) == set(
            project["requires-python"].split(",")
        )
        assert metadata.get_all("Requires-Dist") is None
        for name in names:
            if name.endswith(".py"):
                compile(wheel_contents.read(name), name, "exec")


def test_built_wheel_loads_configuration_resources_without_source_tree(wheel, tmp_path):
    code = """
import sys
sys.path = [sys.argv[1]] + [p for p in sys.path if sys.argv[2] not in p]
from importlib import import_module
for name in ("shared", "pipelines", "main", "runtime", "constants"):
    module = import_module(name)
    assert module.__file__.startswith(sys.argv[1]), (name, module.__file__)
from importlib.metadata import distribution
from shared.configuration import CONFIG_PIPELINES, load_configuration, load_data_settings
from constants import Layer, Schema, StorageRoot
from runtime import DeploymentSettings
selected = load_configuration(
    "bronze_example_order", "bronze-example-order-v2", DeploymentSettings("dev")
)
assert selected.transformation is not None
assert "pipelines.bronze.example_order.transformation" in sys.modules
assert "pipelines.silver.example_order.transformation" not in sys.modules
assert "pipelines.gold.example_customer_orders.transformation" not in sys.modules
for environment in ("dev", "test", "prod"):
    settings = load_data_settings(environment)
    assert settings.volumes == {"raw": "edlunityfiles"}
    assert settings.schemas == {
        "bronze": "raw", "silver": "defined", "gold": "defined",
        "raw": "raw", "defined": "defined"
    }
    assert settings.table_name(Schema.DEFINED, "defined_example") == (
        f"`edl_adherence_adp_{environment}`.`defined`.`defined_example`"
    )
    assert settings.table_name(Schema.RAW, "pipeline_load_control") == (
        settings.control_table
    )
    assert settings.control_table_path == (
        settings.storage_roots["raw"] + "/control/pipeline_load_control"
    )
    assert settings.external_path(Layer.GOLD, "example_pipeline", "orders") == (
        f"abfss://adherence-adp@edlcorestdeu{environment}0001.dfs.core.windows.net"
        "/gold/example_pipeline/orders"
    )
    assert settings.storage_path(StorageRoot.RAW, "ingestionsource/example") == (
        settings.storage_roots["raw"] + "/ingestionsource/example"
    )
    for key, pipeline in CONFIG_PIPELINES.items():
        configuration = load_configuration(pipeline, key, DeploymentSettings(environment))
        assert configuration.pipeline == pipeline
        assert configuration.transformation is not None
        assert all(
            environment in output.namespace
            for output in configuration.transformation.outputs.values()
        )
entrypoint = next(
    entry for entry in distribution("example_data_product").entry_points
    if entry.name == "main"
)
assert entrypoint.value == "main:main"
"""
    subprocess.run(
        [sys.executable, "-I", "-c", code, str(wheel), str(ROOT)],
        cwd=tmp_path,
        check=True,
    )
    subprocess.run(
        [sys.executable, str(ROOT / "build_wheel.py"), "--use-existing"],
        cwd=tmp_path,
        check=True,
    )


@pytest.mark.parametrize(
    "missing_resource",
    [
        "pipelines/bronze/example_order/bronze-example-order-v2.json",
        "shared/configuration/environment-dev-v2.json",
        "shared/configuration/environment-test-v2.json",
        "shared/configuration/environment-prod-v2.json",
        "shared/configuration/application-v2.json",
    ],
)
def test_wheel_validation_rejects_any_missing_packaged_configuration(
    wheel, tmp_path, missing_resource
):
    damaged = tmp_path / wheel.name
    with ZipFile(wheel) as source, ZipFile(damaged, "w") as destination:
        for entry in source.infolist():
            if entry.filename != missing_resource:
                destination.writestr(entry, source.read(entry.filename))
    validate = run_path(str(ROOT / "build_wheel.py"))["validate_wheel"]
    with pytest.raises(RuntimeError, match="Packaged resource is missing"):
        validate(damaged)


def test_wheel_validation_rejects_metadata_version_drift(wheel, tmp_path):
    damaged = tmp_path / wheel.name
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    with ZipFile(wheel) as source, ZipFile(damaged, "w") as destination:
        for entry in source.infolist():
            contents = source.read(entry.filename)
            if entry.filename.endswith(".dist-info/METADATA"):
                contents = contents.replace(
                    f"Version: {project['version']}\n".encode(), b"Version: 999.0.0\n"
                )
            destination.writestr(entry, contents)
    validate = run_path(str(ROOT / "build_wheel.py"))["validate_wheel"]
    with pytest.raises(RuntimeError, match="Wheel version does not match"):
        validate(damaged)
