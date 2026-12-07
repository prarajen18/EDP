from importlib import import_module
from unittest.mock import MagicMock, Mock

import pytest

from constants import Layer


def test_control_records_include_pipeline_dataset_and_layer(
    extract_modules, run_parameters
):
    module = import_module("shared.extract.control_table")
    spark = MagicMock()
    spark.catalog.tableExists.return_value = False
    name = "`product`.`raw`.`pipeline_load_control`"
    path = "abfss://storage/raw/control/pipeline_load_control"
    table = module.LoadControlTable(
        spark, name, path, "workday_extract", Layer.SILVER, Mock()
    )
    table.record_result(
        "supervisory_orgs",
        "load_dt=2026-11-25",
        "table_delta",
        5,
        run_parameters.batch_id,
        "SUCCESS",
        run_parameters.window_start,
    )
    rows, schema = spark.createDataFrame.call_args.args
    columns = [
        definition.strip().split()[0] for definition in schema.strip().split(",")
    ]
    assert columns == [
        "pipeline_id",
        "source_name",
        "partition_name",
        "stage",
        "source_layout",
        "row_count",
        "batch_id",
        "status",
        "error_message",
        "started_at",
        "completed_at",
    ]
    assert rows[0][:9] == (
        "workday_extract",
        "supervisory_orgs",
        "load_dt=2026-11-25",
        "SILVER",
        "table_delta",
        5,
        "run_batch",
        "SUCCESS",
        None,
    )
    assert len(rows[0]) == len(columns)
    spark.createDataFrame.return_value.write.format.return_value.mode.return_value.saveAsTable.assert_called_once_with(
        name
    )
    assert f"LOCATION '{path}'" in spark.sql.call_args.args[0]


def test_control_table_rejects_an_existing_managed_table(extract_modules):
    module = import_module("shared.extract.control_table")
    spark = MagicMock()
    spark.catalog.tableExists.return_value = True
    spark.catalog.getTable.return_value.tableType = "MANAGED"

    with pytest.raises(ValueError, match="different managed/external type"):
        module.LoadControlTable(
            spark,
            "`product`.`raw`.`pipeline_load_control`",
            "abfss://storage/raw/control/pipeline_load_control",
            "workday_extract",
            Layer.SILVER,
            Mock(),
        )

    spark.sql.assert_not_called()


def test_progress_queries_are_isolated_by_pipeline_layer_and_dataset(extract_modules):
    module = import_module("shared.extract.control_table")
    spark = MagicMock()
    spark.catalog.tableExists.return_value = False
    table = module.LoadControlTable(
        spark,
        "`product`.`raw`.`pipeline_load_control`",
        "abfss://storage/raw/control/pipeline_load_control",
        "pipeline_a",
        Layer.GOLD,
        Mock(),
    )
    spark.table.return_value.filter.return_value.select.return_value.distinct.return_value.collect.return_value = [
        {"partition_name": "load_dt=2026-11-25"}
    ]
    assert table.get_completed_partitions("orders") == {"load_dt=2026-11-25"}
    assert [call.args[0] for call in module.F.col.call_args_list] == [
        "pipeline_id",
        "source_name",
        "stage",
        "status",
    ]
    assert [
        call.args[0] for call in module.F.col.return_value.__eq__.call_args_list
    ] == ["pipeline_a", "orders", "GOLD", "SUCCESS"]
