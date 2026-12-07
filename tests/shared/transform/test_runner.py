from importlib import import_module
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from constants import Layer, Operation, RunStatus
from main import main
from shared.configuration.config_loader import PipelineConfiguration
from shared.extract.models import TargetLocation, TargetType
from shared.transform.models import (
    TransformationConfiguration,
    TransformationHandler,
    TransformationOutput,
)


def frame(rows=3):
    result = MagicMock()
    result.persist.return_value = result
    result.count.return_value = rows
    return result


@pytest.fixture
def execution(extract_modules, monkeypatch):
    module = import_module("shared.transform.runner")
    control_table = "`product`.`raw`.`pipeline_load_control`"
    control_table_path = "abfss://storage/raw/control/pipeline_load_control"
    outputs = {
        name: TransformationOutput(
            "`product`.`defined`",
            TargetLocation(table_name=name, table_type=TargetType.MANAGED),
        )
        for name in ("orders", "customers")
    }
    inputs = {"orders": frame(), "customers": frame(2)}
    transformed_outputs = {"orders": frame(), "customers": frame(2)}
    handler = TransformationHandler(
        inputs=frozenset(inputs),
        outputs=frozenset(transformed_outputs),
        transform=Mock(return_value=transformed_outputs),
        validate_inputs=Mock(),
        validate_outputs=Mock(),
    )
    config = PipelineConfiguration(
        pipeline="bronze_example_order",
        layer=Layer.SILVER,
        config_key="bronze-example-order-v2",
        operation=Operation.TRANSFORM,
        transformation=TransformationConfiguration(
            inputs={
                "orders": "`product`.`raw`.`orders`",
                "customers": "`product`.`raw`.`customers`",
            },
            outputs=outputs,
            handler=handler,
            control_table=control_table,
            control_table_path=control_table_path,
        ),
    )
    spark = MagicMock()
    spark.table.side_effect = lambda table: inputs[
        next(
            name
            for name, reference in config.transformation.inputs.items()
            if reference == table
        )
    ]
    control = Mock()
    monkeypatch.setattr(module, "LoadControlTable", Mock(return_value=control))
    runner = module.TransformationRunner(spark, Mock())
    runner._loader = Mock()
    return SimpleNamespace(
        module=module,
        config=config,
        inputs=inputs,
        outputs=transformed_outputs,
        spark=spark,
        control=control,
        handler=handler,
        runner=runner,
    )


def test_all_quality_and_target_checks_precede_any_output_write(
    execution, run_parameters
):
    events = []
    execution.handler.validate_inputs.side_effect = lambda _: events.append("inputs")
    execution.handler.validate_outputs.side_effect = lambda _: events.append("quality")
    writer = execution.runner._loader
    writer.validate_target.side_effect = lambda *_: events.append("target")
    writer.validate_schema.side_effect = lambda *_: events.append("schema")
    writer.overwrite.side_effect = lambda *_: events.append("write")

    execution.runner.run(execution.config, run_parameters)

    execution.module.LoadControlTable.assert_called_once_with(
        execution.spark,
        execution.config.transformation.control_table,
        execution.config.transformation.control_table_path,
        execution.config.pipeline,
        execution.config.layer,
        execution.runner._logger,
    )
    assert events == [
        "inputs",
        "quality",
        "target",
        "schema",
        "target",
        "schema",
        "write",
        "write",
    ]
    execution.handler.transform.assert_called_once_with(execution.inputs)
    execution.handler.validate_outputs.assert_called_once_with(execution.outputs)
    for cached in (*execution.inputs.values(), *execution.outputs.values()):
        cached.count.assert_called_once()
        cached.unpersist.assert_called_once()
    results = [call.args for call in execution.control.record_result.call_args_list]
    assert [(result[0], result[3], result[5]) for result in results] == [
        ("orders", 3, RunStatus.SUCCESS.value),
        ("customers", 2, RunStatus.SUCCESS.value),
    ]


@pytest.mark.parametrize("stage", ["inputs", "outputs", "target", "schema"])
def test_failed_gate_prevents_all_output_writes(execution, run_parameters, stage):
    failure = ValueError("blocking gate failed")
    if stage == "inputs":
        execution.handler.validate_inputs.side_effect = failure
    elif stage == "outputs":
        execution.handler.validate_outputs.side_effect = failure
    elif stage == "target":
        execution.runner._loader.validate_target.side_effect = [None, failure]
    else:
        execution.runner._loader.validate_schema.side_effect = [None, failure]

    with pytest.raises(ValueError, match="blocking gate failed"):
        execution.runner.run(execution.config, run_parameters)

    execution.runner._loader.overwrite.assert_not_called()
    assert execution.control.record_result.call_args.args[5] == RunStatus.FAILED.value
    for cached in execution.inputs.values():
        cached.unpersist.assert_called_once()


def test_handler_must_return_exact_configured_output_names(execution, run_parameters):
    execution.handler.transform.return_value = {
        "orders": frame(),
        "unexpected": frame(),
    }
    with pytest.raises(ValueError, match="output names"):
        execution.runner.run(execution.config, run_parameters)
    execution.runner._loader.overwrite.assert_not_called()


def test_full_refresh_retry_recomputes_outputs_without_partition_skips(
    execution, run_parameters
):
    execution.runner.run(execution.config, run_parameters)
    execution.runner.run(execution.config, run_parameters)
    assert execution.handler.transform.call_count == 2
    assert execution.runner._loader.overwrite.call_count == 4
    execution.control.get_completed_partitions.assert_not_called()


def test_later_write_failure_reports_partial_publication(execution, run_parameters):
    execution.runner._loader.overwrite.side_effect = [
        None,
        RuntimeError("write failed"),
    ]
    with pytest.raises(RuntimeError, match="write failed"):
        execution.runner.run(execution.config, run_parameters)
    assert execution.runner._loader.overwrite.call_count == 2
    results = [call.args for call in execution.control.record_result.call_args_list]
    assert [(result[0], result[5]) for result in results] == [
        ("orders", RunStatus.SUCCESS.value),
        ("pipeline", RunStatus.FAILED.value),
    ]


def test_failure_audit_cannot_mask_the_original_quality_error(
    execution, run_parameters
):
    execution.handler.validate_inputs.side_effect = ValueError("invalid input")
    execution.control.record_result.side_effect = RuntimeError("audit unavailable")
    with pytest.raises(ValueError, match="invalid input"):
        execution.runner.run(execution.config, run_parameters)
    execution.runner._logger.exception.assert_called()


def test_generated_bronze_frames_are_written_without_reading_tables(
    execution, run_parameters
):
    generated = {"orders": frame()}
    handler = replace(
        execution.handler,
        inputs=frozenset(),
        outputs=frozenset({"orders"}),
        generate=Mock(return_value=generated),
    )
    config = replace(
        execution.config,
        layer=Layer.BRONZE,
        transformation=replace(
            execution.config.transformation,
            inputs={},
            outputs={"orders": execution.config.transformation.outputs["orders"]},
            handler=handler,
        ),
    )

    execution.runner.run(config, run_parameters)

    execution.spark.table.assert_not_called()
    handler.generate.assert_called_once_with(execution.spark)
    execution.runner._loader.overwrite.assert_called_once()


def test_entrypoint_dispatches_transformations_without_extract(
    execution, task_parameters, monkeypatch
):
    factory = Mock(return_value=execution.runner)
    monkeypatch.setattr(execution.module, "TransformationRunner", factory)
    execution.runner.run = Mock()
    monkeypatch.setattr(
        import_module("main"), "load_configuration", lambda *args: execution.config
    )
    main(**task_parameters)
    config, parameters = execution.runner.run.call_args.args
    assert config.pipeline == "bronze_example_order"
    assert parameters.batch_id == "run_batch"
