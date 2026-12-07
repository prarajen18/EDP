import os
from datetime import timedelta
from hashlib import sha256

import pendulum
from airflow.providers.databricks.operators.databricks import DatabricksRunNowOperator
from airflow.sdk import DAG, CronDataIntervalTimetable

# When adopting this template, use your product name and match CI's ProductKey.
PRODUCT_KEY = "example-product"
DEPLOYMENT_ENVIRONMENT = os.getenv("DEPLOYMENT_ENVIRONMENT", "dev")
DATABRICKS_CONN_ID = os.getenv("AIRFLOW_DATABRICKS_CONN_ID", "databricks_default")
PRODUCT_WORKFLOW_NAME = f"{PRODUCT_KEY}-{DEPLOYMENT_ENVIRONMENT}-medallion"


def batch_identifier(run_id: str) -> str:
    """Create a stable path-safe identifier for one Airflow run.

    Args:
        run_id: Airflow DAG run identifier, reused across task retries.

    Returns:
        SHA-256 hex digest suitable for passing as a batch ID.
    """
    return sha256(run_id.encode("utf-8")).hexdigest()


RUN_PARAMETERS = {
    "window_start": "{{ data_interval_start.isoformat() }}",
    "window_end": "{{ data_interval_end.isoformat() }}",
    "batch_id": "{{ dag_run.run_id | batch_identifier }}",
}


with DAG(
    dag_id=PRODUCT_WORKFLOW_NAME,
    description="Trigger the Databricks product workflow that enforces layer dependencies.",
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    schedule=CronDataIntervalTimetable("@daily", timezone="UTC"),
    catchup=False,
    is_paused_upon_creation=True,
    user_defined_filters={"batch_identifier": batch_identifier},
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
    },
    tags=[PRODUCT_KEY, DEPLOYMENT_ENVIRONMENT, "databricks"],
) as dag:
    run_medallion = DatabricksRunNowOperator(
        task_id="run_medallion",
        databricks_conn_id=DATABRICKS_CONN_ID,
        job_name=PRODUCT_WORKFLOW_NAME,
        job_parameters=RUN_PARAMETERS,
        idempotency_token="{{ (dag.dag_id ~ ':' ~ dag_run.run_id) | batch_identifier }}",
        repair_run=False,
        forward_dag_params=False,
        openlineage_inject_parent_job_info=False,
        wait_for_termination=True,
        deferrable=True,
    )
