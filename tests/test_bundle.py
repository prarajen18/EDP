import ast
import re
from dataclasses import fields
import tomllib
from pathlib import Path

import yaml

from shared.configuration import (
    CONFIG_PIPELINES,
    load_configuration,
)
from constants import DEPLOYMENT_ENVIRONMENTS, Layer
from runtime import (
    DeploymentSettings,
    RunParameters,
)

ROOT = Path(__file__).resolve().parents[1]
RUN_INPUTS = {field.name for field in fields(RunParameters)}
DEPLOYMENT_INPUTS = {field.name for field in fields(DeploymentSettings)}
DEPLOY_STAGE_IF = "${{ if eq(parameters.deploymentAction, 'Deploy') }}"


def load_jobs():
    bundle = yaml.safe_load((ROOT / "databricks.yml").read_text())
    defaults = {
        f"${{var.{name}}}": definition["default"]
        for name, definition in bundle["variables"].items()
        if definition.get("type") == "complex"
    }

    def resolve(value):
        if isinstance(value, dict):
            return {key: resolve(item) for key, item in value.items()}
        if isinstance(value, list):
            return [resolve(item) for item in value]
        if isinstance(value, str) and value in defaults:
            return resolve(defaults[value])
        return value

    jobs = {}
    for path in sorted((ROOT / "resources").glob("*.yml")):
        resource = yaml.safe_load(path.read_text())["resources"]["jobs"]
        assert not jobs.keys() & resource.keys(), f"Duplicate job definitions in {path}"
        jobs.update(resource)
    return resolve(jobs)


def pipeline_jobs():
    return {
        key: job
        for key, job in load_jobs().items()
        if any("python_wheel_task" in task for task in job["tasks"])
    }


def test_jobs_deploy_the_same_wheel_with_fixed_pipeline_and_config_defaults():
    jobs = pipeline_jobs()
    assert len(jobs) == len(CONFIG_PIPELINES)
    deployed = set()
    for key, job in jobs.items():
        suffix = key.replace("_", "-")
        assert job["name"] == f"${{var.product_key}}-${{bundle.target}}-{suffix}"
        assert {parameter["name"] for parameter in job["parameters"]} == RUN_INPUTS
        assert "schedule" not in job
        task = job["tasks"][0]
        assert task["libraries"] == [{"whl": "../dist/example_data_product-*.whl"}]
        wheel = task["python_wheel_task"]
        assert wheel["package_name"] == "example_data_product"
        assert wheel["entry_point"] == "main"
        inputs = wheel["named_parameters"]
        assert CONFIG_PIPELINES[inputs["config_key"]] == inputs["pipeline"]
        deployed.add(inputs["config_key"])
        config = load_configuration(
            inputs["pipeline"], inputs["config_key"], DeploymentSettings("dev")
        )
        assert config.layer.value == job["tags"]["stage"]
        assert set(inputs) == RUN_INPUTS | DEPLOYMENT_INPUTS | {
            "pipeline",
            "config_key",
        }
        assert inputs["environment"] == "${bundle.target}"
        for name in DEPLOYMENT_INPUTS - {"environment"}:
            assert inputs[name] == f"${{var.{name}}}"
        for name in RUN_INPUTS:
            assert inputs[name] == "{{job.parameters." + name + "}}"
    assert deployed == set(CONFIG_PIPELINES)
    assert {job["tags"]["stage"] for job in jobs.values()} == set(Layer)


def test_bundle_build_and_environment_variables_cover_deployment_settings():
    bundle = yaml.safe_load((ROOT / "databricks.yml").read_text())
    assert bundle["artifacts"]["product_wheel"]["type"] == "whl"
    assert "build_wheel.py" in bundle["artifacts"]["product_wheel"]["build"]
    assert set(bundle["targets"]) == set(DEPLOYMENT_ENVIRONMENTS)
    assert set(bundle["variables"]) == {
        "wheel_build_flags",
        "product_key",
        "cluster_policy_id",
        "spark_version",
        "node_type_id",
        "min_workers",
        "max_workers",
        "job_cluster",
        "run_parameters",
    }
    assert DEPLOYMENT_INPUTS == {"environment"}
    global_variables = yaml.safe_load(
        (ROOT / "ci-cd/variables/global.yml").read_text()
    )["variables"]
    assert global_variables["DatabricksSparkVersion"] == "18.x-scala2.13"
    assert {
        "DatabricksClusterPolicyId",
        "DatabricksNodeTypeId",
        "DatabricksMinWorkers",
        "DatabricksMaxWorkers",
    } <= global_variables.keys()
    for environment in DEPLOYMENT_ENVIRONMENTS:
        assert (
            bundle["workspace"]["root_path"].replace("${bundle.target}", environment)
            == f"/Shared/.bundle/${{var.product_key}}/{environment}"
        )
        variables = yaml.safe_load(
            (ROOT / f"ci-cd/variables/{environment}.yml").read_text()
        )["variables"]
        assert set(variables) == {
            "AzureDevOpsEnvironment",
            "AzureServiceConnection",
            "DatabricksHost",
        }
        approval_environment = variables["AzureDevOpsEnvironment"]
        assert isinstance(approval_environment, str) and approval_environment.strip()
    template = yaml.safe_load(
        (ROOT / "ci-cd/templates/deploy-databricks-product.yml").read_text()
    )
    assert len(template["stages"]) == 2
    deploy = template["stages"][1][DEPLOY_STAGE_IF][0]
    deploy_steps = deploy["jobs"][0]["strategy"]["runOnce"]["deploy"]["steps"]
    deployment = next(
        step for step in deploy_steps if step.get("template") == "databricks-bundle.yml"
    )
    assert deployment["parameters"]["command"] == "deploy"
    assert deployment["parameters"]["wheelBuildFlags"] == "--use-existing"
    validate_steps = template["stages"][0]["jobs"][0]["steps"]
    validation = next(
        step
        for step in validate_steps
        if step.get("template") == "databricks-bundle.yml"
    )
    assert validation["parameters"]["command"] == "validate"
    assert "wheelBuildFlags" not in validation["parameters"]
    shared = yaml.safe_load(
        (ROOT / "ci-cd/templates/databricks-bundle.yml").read_text()
    )
    environment_parameter = next(
        parameter
        for parameter in shared["parameters"]
        if parameter["name"] == "environment"
    )
    assert set(environment_parameter["values"]) == set(DEPLOYMENT_ENVIRONMENTS)
    step = next(step for step in shared["steps"] if step.get("task") == "AzureCLI@2")
    assert step["inputs"]["azureSubscription"] == "$(AzureServiceConnection)"
    assert {
        key.removeprefix("BUNDLE_VAR_")
        for key in step["env"]
        if key.startswith("BUNDLE_VAR_")
    } == {
        name
        for name, definition in bundle["variables"].items()
        if definition.get("type") != "complex"
    }
    assert (
        'databricks bundle "${{ parameters.command }}" '
        '--target "${{ parameters.environment }}"'
    ) in step["inputs"]["inlineScript"].splitlines()


def test_ci_deploys_only_after_validation_with_the_same_wheel_and_approval_boundary():
    template_path = ROOT / "ci-cd/templates/deploy-databricks-product.yml"
    template = yaml.safe_load(template_path.read_text())
    validate, conditional_deploy = template["stages"]
    assert set(conditional_deploy) == {DEPLOY_STAGE_IF}
    (deploy,) = conditional_deploy[DEPLOY_STAGE_IF]
    assert validate["stage"] == "Validate"
    assert deploy["stage"] == "Deploy"
    assert deploy["dependsOn"] == "Validate"
    assert deploy["condition"] == "succeeded()"
    job = deploy["jobs"][0]
    assert job["environment"] == {"name": "${{ parameters.azureDevOpsEnvironment }}"}
    validation_steps = validate["jobs"][0]["steps"]
    deployment_steps = job["strategy"]["runOnce"]["deploy"]["steps"]
    publish = next(
        step
        for step in validation_steps
        if step.get("task") == "PublishPipelineArtifact@1"
    )
    download = next(
        step
        for step in deployment_steps
        if step.get("task") == "DownloadPipelineArtifact@2"
    )
    assert publish["inputs"]["artifact"] == download["inputs"]["artifact"]
    assert publish["inputs"]["targetPath"] == download["inputs"]["path"]
    bundle_validation = next(
        i
        for i, step in enumerate(validation_steps)
        if step.get("template") == "databricks-bundle.yml"
    )
    assert [
        step["script"]
        for step in validation_steps[:bundle_validation]
        if "script" in step
    ] == [
        'pip install --index-url "$(NEXUSCLOUD_INSTALL_URL)" poetry poetry-plugin-export',
        "poetry install",
        "poetry run python -m compileall -q src airflow/dags",
        "poetry run poe lint:check",
        "poetry run pytest -q tests airflow/tests",
        "poetry run python build_wheel.py",
    ]
    for environment in DEPLOYMENT_ENVIRONMENTS:
        entrypoint = yaml.safe_load(
            (ROOT / f"ci-cd/deploy-{environment}-databricks-product.yml").read_text()
        )
        assert {"template": f"variables/{environment}.yml"} in entrypoint["variables"]
        assert (
            entrypoint["stages"][0]["template"]
            == "templates/deploy-databricks-product.yml"
        )
        assert entrypoint["parameters"] == [
            {
                "name": "deploymentAction",
                "displayName": "Deployment action",
                "type": "string",
                "default": "Validate",
                "values": ["Validate", "Deploy"],
            }
        ]
        assert entrypoint["stages"][0]["parameters"] == {
            "environment": environment,
            "azureDevOpsEnvironment": "${{ variables.AzureDevOpsEnvironment }}",
            "deploymentAction": "${{ parameters.deploymentAction }}",
        }
    for path in (ROOT / "ci-cd").rglob("*.yml"):
        contents = path.read_text().lower()
        assert "terraform" not in contents
        assert "tfstate" not in contents
        assert "productstate" not in contents
    assert not list((ROOT / "terraform").rglob("*.tf"))
    assert not list((ROOT / "terraform").rglob("*.tfvars"))


def test_ci_checks_out_source_before_validation_and_preserves_the_downloaded_wheel():
    def expand_steps(path, steps):
        for step in steps:
            if "template" in step:
                included = path.parent / step["template"]
                yield from expand_steps(
                    included, yaml.safe_load(included.read_text())["steps"]
                )
            else:
                yield step

    template_path = ROOT / "ci-cd/templates/deploy-databricks-product.yml"
    validate, conditional_deploy = yaml.safe_load(template_path.read_text())["stages"]
    (deploy,) = conditional_deploy[DEPLOY_STAGE_IF]
    validation_steps = list(expand_steps(template_path, validate["jobs"][0]["steps"]))
    deploy_steps = deploy["jobs"][0]["strategy"]["runOnce"]["deploy"]["steps"]
    deployment_steps = list(expand_steps(template_path, deploy_steps))
    for steps in (validation_steps, deployment_steps):
        assert [
            i for i, step in enumerate(steps) if step.get("checkout") == "self"
        ] == [0]
    download = next(
        i
        for i, step in enumerate(deployment_steps)
        if step.get("task") == "DownloadPipelineArtifact@2"
    )
    bundle = next(
        i for i, step in enumerate(deployment_steps) if step.get("task") == "AzureCLI@2"
    )
    assert download < bundle


def test_common_job_configuration_is_consistent_after_yaml_merge():
    jobs = pipeline_jobs()
    reference = jobs["bronze_example_order"]
    for job in jobs.values():
        assert job["parameters"] == reference["parameters"]
        assert (
            job["job_clusters"][0]["new_cluster"]
            == reference["job_clusters"][0]["new_cluster"]
        )
        task = job["tasks"][0]
        reference_task = reference["tasks"][0]
        assert task["libraries"] == reference_task["libraries"]
        assert {
            key: value
            for key, value in task["python_wheel_task"]["named_parameters"].items()
            if key not in {"pipeline", "config_key"}
        } == {
            key: value
            for key, value in reference_task["python_wheel_task"][
                "named_parameters"
            ].items()
            if key not in {"pipeline", "config_key"}
        }


def test_product_workflow_calls_each_pipeline_job_once_without_its_own_compute():
    jobs = load_jobs()
    workflow = jobs["medallion"]
    child_jobs = pipeline_jobs()
    assert set(jobs) == set(child_jobs) | {"medallion"}
    assert workflow["name"] == "${var.product_key}-${bundle.target}-medallion"
    assert workflow["max_concurrent_runs"] == 1
    assert workflow["queue"]["enabled"] is True
    assert workflow["parameters"] == jobs["bronze_example_order"]["parameters"]
    assert "schedule" not in workflow
    assert "job_clusters" not in workflow
    tasks = workflow["tasks"]
    assert len(tasks) == len(child_jobs)
    assert len({task["task_key"] for task in tasks}) == len(tasks)
    references = []
    for task in tasks:
        reference = re.fullmatch(
            r"\$\{resources\.jobs\.([a-z_]+)\.id\}",
            task["run_job_task"]["job_id"],
        )
        assert reference is not None
        references.append(reference.group(1))
        assert "python_wheel_task" not in task
        assert "job_cluster_key" not in task
        assert "libraries" not in task
    assert set(references) == set(child_jobs)


def test_product_workflow_enforces_actual_data_dependencies():
    jobs = load_jobs()
    tasks = {task["task_key"]: task for task in jobs["medallion"]["tasks"]}
    assert set(tasks) == set(pipeline_jobs())
    expected_dependencies = {
        "bronze_example_order": set(),
        "bronze_example_user": set(),
        "silver_example_order": {"bronze_example_order"},
        "silver_example_user": {"bronze_example_user"},
        "gold_example_customer_orders": {"silver_example_order", "silver_example_user"},
    }
    for key, task in tasks.items():
        assert task["run_job_task"]["job_id"] == f"${{resources.jobs.{key}.id}}"
        assert task["run_if"] == "ALL_SUCCESS"
        dependencies = {item["task_key"] for item in task.get("depends_on", [])}
        assert dependencies == expected_dependencies[key]
        assert key not in dependencies


def test_product_workflow_forwards_only_identical_execution_inputs():
    workflow = load_jobs()["medallion"]
    for task in workflow["tasks"]:
        assert task["run_job_task"]["job_parameters"] == {
            name: "{{job.parameters." + name + "}}" for name in RUN_INPUTS
        }


def test_failed_pipeline_retries_are_owned_by_databricks_workflow_tasks():
    workflow = load_jobs()["medallion"]
    for task in workflow["tasks"]:
        assert task["max_retries"] == 2
        assert task["min_retry_interval_millis"] == 300000
        assert task["retry_on_timeout"] is False
    assert workflow["max_concurrent_runs"] == 1


def test_bundle_includes_pipeline_resource_files():
    bundle = yaml.safe_load((ROOT / "databricks.yml").read_text())
    assert "resources/*.yml" in bundle["include"]


def test_ci_uses_global_variables():
    global_variables = yaml.safe_load(
        (ROOT / "ci-cd/variables/global.yml").read_text()
    )["variables"]
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    project = pyproject["project"]
    python_version = re.fullmatch(r"(\d+\.\d+)", global_variables["PYTHON_VERSION"])
    assert python_version is not None
    python_minor_version = python_version.group(1)
    assert project["requires-python"].startswith(f">={python_minor_version}.")
    nexus = pyproject["tool"]["poetry"]["source"][0]
    assert global_variables["NEXUSCLOUD_INSTALL_URL"] == nexus["url"]
    assert global_variables["CI_NUMBER"]
    entrypoints = [
        ROOT / "ci-cd/pull-request.yml",
        *(
            ROOT / f"ci-cd/deploy-{environment}-databricks-product.yml"
            for environment in DEPLOYMENT_ENVIRONMENTS
        ),
    ]
    for entrypoint in entrypoints:
        variables = yaml.safe_load(entrypoint.read_text())["variables"]
        assert variables.count({"template": "variables/global.yml"}) == 1
        for variable in variables:
            assert variable.get("name") != "CI_NUMBER"
            if "template" in variable:
                assert (entrypoint.parent / variable["template"]).is_file()


def test_bootstrap_configuration_matches_shared_ci_tooling():
    tooling = yaml.safe_load((ROOT / "ci-cd/variables/global.yml").read_text())[
        "variables"
    ]
    python_version = re.fullmatch(r"(\d+\.\d+)", tooling["PYTHON_VERSION"])
    assert python_version is not None
    python_minor_version = python_version.group(1)
    for path, version_pattern, registry_pattern in (
        (
            "python_setup.sh",
            r'^PYTHON_VERSION="([^"]+)"$',
            r'^PACKAGE_INDEX_URL="([^"]+)"$',
        ),
        (
            "python_setup.ps1",
            r'^\$pythonVersion = "([^"]+)"$',
            r'^\$packageIndexUrl = "([^"]+)"$',
        ),
    ):
        contents = (ROOT / path).read_text()
        version = re.search(version_pattern, contents, re.MULTILINE)
        registry = re.search(registry_pattern, contents, re.MULTILINE)
        assert version is not None
        assert registry is not None
        assert version.group(1) == python_minor_version
        assert registry.group(1) == tooling["NEXUSCLOUD_INSTALL_URL"]


def test_all_packaged_python_is_valid_without_notebook_magics():
    for source in (ROOT / "src").rglob("*.py"):
        ast.parse(source.read_text(), filename=str(source))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["name"] == "example-data-product"
    assert project["requires-python"] == ">=3.12.16,<3.13"
    assert project["dependencies"] == []
    assert project["scripts"]["main"] == "main:main"


def test_source_packages_are_directly_under_src():
    assert (ROOT / "src/pipelines").is_dir()
    assert (ROOT / "src/shared").is_dir()
    assert not (ROOT / "src/example_data_product").exists()
