from pathlib import Path

from airflow.models import DagBag

DAGS_FOLDER = Path(__file__).parents[1] / "dags"


def load_dag():
    dag_bag = DagBag(dag_folder=str(DAGS_FOLDER))
    assert dag_bag.import_errors == {}
    return dag_bag.dags.get("example-product-dev-medallion")


def test_dag_configuration():
    dag = load_dag()

    assert dag is not None
    assert dag.catchup is False
    assert dag.is_paused_upon_creation is True
    assert str(dag.schedule) == "@daily"
    assert set(dag.task_ids) == {"run_bronze", "run_silver", "run_gold"}


def test_databricks_job_configuration():
    dag = load_dag()

    for stage in ("bronze", "silver", "gold"):
        task = dag.get_task(f"run_{stage}")
        assert task.databricks_conn_id == "databricks_default"
        assert task.job_name == f"example-product-dev-{stage}"
        assert task.job_parameters == {
            "product_key": "example-product",
            "environment": "dev",
            **(
                {
                    "source_path": "",
                    "target_table": "",
                }
                if stage == "bronze"
                else {}
            ),
        }


def test_bronze_passes_source_and_target_from_environment(monkeypatch):
    source_path = "abfss://landing@storage.dfs.core.windows.net/customers"
    target_table = "product_dev.raw.customers"
    monkeypatch.setenv("BRONZE_SOURCE_PATH", source_path)
    monkeypatch.setenv("BRONZE_TARGET_TABLE", target_table)

    task = load_dag().get_task("run_bronze")

    assert task.job_parameters["source_path"] == source_path
    assert task.job_parameters["target_table"] == target_table


def test_stage_order():
    dag = load_dag()

    assert dag.get_task("run_bronze").downstream_task_ids == {"run_silver"}
    assert dag.get_task("run_silver").downstream_task_ids == {"run_gold"}
    assert dag.get_task("run_gold").downstream_task_ids == set()
