import logging
from dataclasses import replace
from importlib import import_module

import pytest

from constants import Operation
from main import main


@pytest.fixture(autouse=True)
def isolate_spark_execution(monkeypatch):
    module = import_module("main")
    original = module.load_configuration
    monkeypatch.setattr(
        module,
        "load_configuration",
        lambda *args: replace(
            original(*args), operation=Operation.NO_IO_EXAMPLE, datasets=()
        ),
    )


@pytest.mark.parametrize(
    "pipeline,key",
    [
        ("bronze_example_order", "bronze-example-order-v2"),
        ("silver_example_user", "silver-example-user-v2"),
    ],
)
def test_explicit_no_io_entrypoint(pipeline, key, caplog, task_parameters):
    task_parameters.update(pipeline=pipeline, config_key=key)
    with caplog.at_level(logging.INFO):
        main(**task_parameters)
    assert "no data has been transformed" in caplog.text


def test_entrypoint_rejects_unknown_parameters(cli_arguments):
    with pytest.raises(SystemExit):
        main(cli_arguments + ["--secret", "not-a-secret"])


def test_entrypoint_rejects_arbitrary_configuration_path(task_parameters):
    task_parameters.update(
        pipeline="bronze_example_order", config_key="/tmp/config.json"
    )
    with pytest.raises(ValueError):
        main(**task_parameters)


def test_entrypoint_rejects_missing_execution_inputs(cli_arguments):
    with pytest.raises(SystemExit):
        main(cli_arguments[:-2])


def test_entrypoint_does_not_execute_the_product_workflow(task_parameters):
    task_parameters["pipeline"] = "medallion"
    with pytest.raises(SystemExit):
        main(**task_parameters)


def test_entrypoint_accepts_databricks_named_parameters(caplog, task_parameters):
    with caplog.at_level(logging.INFO):
        main(**task_parameters)
    assert "pipeline=bronze_example_order" in caplog.text


def test_entrypoint_rejects_unapproved_named_parameters(task_parameters):
    with pytest.raises(SystemExit):
        main(**task_parameters, secret="not-a-secret")


@pytest.mark.parametrize(
    "name",
    ["catalog", "schema", "table_name", "source_root", "target_root", "control_path"],
)
def test_entrypoint_rejects_data_configuration_overrides(task_parameters, name):
    with pytest.raises(SystemExit):
        main(**task_parameters, **{name: "unapproved_override"})


def test_cli_and_keyword_entrypoints_have_the_same_contract(
    cli_arguments, task_parameters, caplog
):
    with caplog.at_level(logging.INFO):
        main(cli_arguments)
        main(**task_parameters)
    starts = [
        record.message
        for record in caplog.records
        if record.message.startswith("Starting")
    ]
    assert len(starts) == 2
    assert starts[0] == starts[1]
