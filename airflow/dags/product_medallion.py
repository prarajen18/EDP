import os
from datetime import timedelta

import pendulum
from airflow.providers.databricks.operators.databricks import DatabricksRunNowOperator
from airflow.sdk import DAG

PRODUCT_KEY = os.getenv("PRODUCT_KEY", "example-product")
DEPLOYMENT_ENVIRONMENT = os.getenv("DEPLOYMENT_ENVIRONMENT", "dev")
DATABRICKS_CONN_ID = os.getenv("AIRFLOW_DATABRICKS_CONN_ID", "databricks_default")
BRONZE_SOURCE_PATH = os.getenv("BRONZE_SOURCE_PATH", "")
BRONZE_TARGET_TABLE = os.getenv("BRONZE_TARGET_TABLE", "")


def job_name(stage: str) -> str:
    return f"{PRODUCT_KEY}-{DEPLOYMENT_ENVIRONMENT}-{stage}"


with DAG(
    dag_id=f"{PRODUCT_KEY}-{DEPLOYMENT_ENVIRONMENT}-medallion",
    description="Run the product bronze, silver, and gold Databricks jobs in order.",
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    schedule="@daily",
    catchup=False,
    is_paused_upon_creation=True,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
    },
    tags=[PRODUCT_KEY, DEPLOYMENT_ENVIRONMENT, "databricks"],
) as dag:
    run_bronze = DatabricksRunNowOperator(
        task_id="run_bronze",
        databricks_conn_id=DATABRICKS_CONN_ID,
        job_name=job_name("bronze"),
        job_parameters={
            "product_key": PRODUCT_KEY,
            "environment": DEPLOYMENT_ENVIRONMENT,
            "source_path": BRONZE_SOURCE_PATH,
            "target_table": BRONZE_TARGET_TABLE,
        },
        deferrable=True,
    )

    run_silver = DatabricksRunNowOperator(
        task_id="run_silver",
        databricks_conn_id=DATABRICKS_CONN_ID,
        job_name=job_name("silver"),
        job_parameters={
            "product_key": PRODUCT_KEY,
            "environment": DEPLOYMENT_ENVIRONMENT,
        },
        deferrable=True,
    )

    run_gold = DatabricksRunNowOperator(
        task_id="run_gold",
        databricks_conn_id=DATABRICKS_CONN_ID,
        job_name=job_name("gold"),
        job_parameters={
            "product_key": PRODUCT_KEY,
            "environment": DEPLOYMENT_ENVIRONMENT,
        },
        deferrable=True,
    )

    run_bronze >> run_silver >> run_gold
