from importlib import import_module
import sys
from types import ModuleType
from unittest.mock import Mock

import pytest

from main import main
from shared.configuration import load_data_settings
from constants import Layer, Operation, TargetType
from shared.configuration.config_loader import PipelineConfiguration
from shared.extract.models import DatasetConfig, SourceLocation, TargetLocation


@pytest.fixture
def runners(extract_modules, monkeypatch):
    _, module = extract_modules
    control_table = import_module("shared.extract.control_table")
    monkeypatch.setattr(control_table, "LoadControlTable", Mock())
    dbutils = ModuleType("pyspark.dbutils")
    dbutils.DBUtils = Mock()
    monkeypatch.setitem(sys.modules, "pyspark.dbutils", dbutils)
    instances = [Mock(), Mock()]
    factory = Mock(side_effect=instances)
    monkeypatch.setattr(module, "ExtractOrchestrator", factory)
    settings = load_data_settings("dev")
    datasets = tuple(
        DatasetConfig(
            name,
            SourceLocation(),
            TargetLocation(table_name=name, table_type=TargetType.MANAGED),
            settings.namespace(Layer.BRONZE),
            settings.control_table,
            "bronze_example_order",
            Layer.BRONZE,
            settings.control_table_path,
        )
        for name in ("supervisory_orgs", "cost_centers")
    )
    config = PipelineConfiguration(
        "bronze_example_order",
        Layer.BRONZE,
        "bronze-example-order-v2",
        Operation.EXTRACT,
        datasets,
    )
    monkeypatch.setattr("main.load_configuration", lambda *args: config)
    return instances


def test_entrypoint_runs_all_datasets_with_shared_execution_inputs(
    runners, task_parameters
):
    main(**task_parameters)
    assert [runner.run.call_args.args[0].source_name for runner in runners] == [
        "supervisory_orgs",
        "cost_centers",
    ]
    settings = load_data_settings("dev")
    expected_bronze_namespace = settings.namespace(Layer.BRONZE)
    expected_control_table = settings.control_table
    expected_control_table_path = settings.control_table_path
    for runner in runners:
        dataset, parameters = runner.run.call_args.args
        assert dataset.namespace == expected_bronze_namespace
        assert dataset.target.resolved_path == ""
        assert dataset.control_table == expected_control_table
        assert dataset.control_table_path == expected_control_table_path
        assert parameters.batch_id == "run_batch"


@pytest.mark.parametrize("failed", [(True, False), (False, True), (True, True)])
def test_failed_datasets_do_not_prevent_later_attempts_but_fail_the_pipeline(
    runners, task_parameters, failed, caplog
):
    for runner, failure in zip(runners, failed):
        if failure:
            runner.run.side_effect = ValueError("dataset execution failed")
    with pytest.raises(ExceptionGroup) as result:
        main(**task_parameters)
    assert len(result.value.exceptions) == sum(failed)
    assert all(runner.run.call_count == 1 for runner in runners)
    assert "Dataset bronze_example_order/" in caplog.text
    assert all(error.__notes__ for error in result.value.exceptions)
