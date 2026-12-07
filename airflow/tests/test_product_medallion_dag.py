from dataclasses import fields
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pendulum
import pytest
import yaml
from airflow.exceptions import AirflowException
from airflow.models import DagBag
from airflow.providers.databricks.operators import databricks
from airflow.providers.databricks.utils.databricks import RunState
from airflow.serialization.serialized_objects import DagSerialization
from airflow.timetables.base import TimeRestriction

from runtime import RunParameters

DAG_FILE = Path(__file__).parents[1] / "dags" / "product_medallion.py"
ROOT = Path(__file__).parents[2]
RUN_ID = 123
JOB_ID = 456
RUN_PAGE_URL = "https://example.azuredatabricks.net/jobs/456/runs/123"


def load_dag():
    bag = DagBag(dag_folder=str(DAG_FILE))
    assert bag.import_errors == {}
    assert len(bag.dags) == 1
    return next(iter(bag.dags.values()))


def render_task(run_id="manual__2026-11-25T00:00:00+00:00 / retry"):
    dag = load_dag()
    task = dag.get_task("run_medallion")
    context = {
        "dag": dag,
        "data_interval_start": pendulum.datetime(2026, 11, 25, tz="UTC"),
        "data_interval_end": pendulum.datetime(2026, 11, 26, tz="UTC"),
        "dag_run": SimpleNamespace(run_id=run_id),
        "ti": Mock(),
    }
    task.render_template_fields(context)
    return task, context


def terminal_event(result, repair=False):
    return {
        "run_id": RUN_ID,
        "run_page_url": RUN_PAGE_URL,
        "run_state": RunState(
            life_cycle_state="TERMINATED",
            result_state=result,
            state_message="workflow finished",
        ).to_json(),
        "repair_run": repair,
        "errors": [] if result == "SUCCESS" else ["silver pipeline failed"],
    }


def test_dag_configuration():
    dag = load_dag()
    assert dag.catchup is False
    assert dag.is_paused_upon_creation is True
    assert dag.task_ids == ["run_medallion"]
    task = dag.get_task("run_medallion")
    assert task.upstream_task_ids == set()
    assert task.downstream_task_ids == set()
    assert task.wait_for_termination is True
    assert task.deferrable is True
    assert task.cancel_previous_runs is False
    assert task.repair_run is False
    assert task.forward_dag_params is False
    assert task.openlineage_inject_parent_job_info is False


def test_airflow_selects_the_deployed_product_workflow_despite_environment_override(
    monkeypatch,
):
    monkeypatch.setenv("PRODUCT_KEY", "wrong-product")
    dag = load_dag()
    task = dag.get_task("run_medallion")
    variables = yaml.safe_load((ROOT / "ci-cd/variables/global.yml").read_text())[
        "variables"
    ]
    jobs = yaml.safe_load((ROOT / "resources/jobs.yml").read_text())["resources"][
        "jobs"
    ]
    expected = (
        jobs["medallion"]["name"]
        .replace("${var.product_key}", variables["ProductKey"])
        .replace("${bundle.target}", "dev")
    )
    assert dag.dag_id == expected
    assert task.job_name == expected
    assert task.databricks_conn_id == "databricks_default"
    assert set(task.job_parameters) == {field.name for field in fields(RunParameters)}


@pytest.mark.parametrize("manual", [False, True], ids=["scheduled", "manual"])
def test_timetable_supplies_the_previous_completed_utc_day(manual):
    dag = load_dag()
    timetable = DagSerialization.from_dict(DagSerialization.to_dict(dag)).timetable
    start = pendulum.datetime(2026, 11, 25, tz="UTC")
    end = start.add(days=1)
    if manual:
        interval = timetable.infer_manual_data_interval(run_after=end.add(hours=12))
    else:
        run = timetable.next_dagrun_info(
            last_automated_data_interval=None,
            restriction=TimeRestriction(earliest=start, latest=None, catchup=True),
        )
        assert run is not None
        interval = run.data_interval
        assert run.run_after == end
    task = dag.get_task("run_medallion")
    task.render_template_fields(
        {
            "dag": dag,
            "dag_run": SimpleNamespace(run_id="example_run"),
            "data_interval_start": interval.start,
            "data_interval_end": interval.end,
            "ti": Mock(),
        }
    )
    parameters = RunParameters.from_strings(**task.job_parameters)
    assert (parameters.window_start, parameters.window_end) == (start, end)


def test_run_inputs_and_idempotency_are_stable_across_retries():
    run_id = "manual__2026-11-25T00:00:00+00:00 / retry"
    task, context = render_task(run_id)
    parameters = RunParameters.from_strings(**task.job_parameters)
    assert parameters.window_start.isoformat() == "2026-11-25T00:00:00+00:00"
    assert parameters.window_end.isoformat() == "2026-11-26T00:00:00+00:00"
    assert parameters.batch_id == sha256(run_id.encode()).hexdigest()
    expected_token = sha256(f"{context['dag'].dag_id}:{run_id}".encode()).hexdigest()
    assert task.idempotency_token == expected_token
    retry, _ = render_task(run_id)
    assert retry.idempotency_token == task.idempotency_token
    assert retry.job_parameters == task.job_parameters
    another, _ = render_task("another_run")
    assert another.idempotency_token != task.idempotency_token
    assert len(expected_token) == 64


def test_submission_calls_only_the_parent_job_with_execution_inputs(monkeypatch):
    task, context = render_task()
    hook = Mock()
    hook.find_job_id_by_name.return_value = JOB_ID
    hook.run_now.return_value = RUN_ID
    monkeypatch.setattr(type(task), "_hook", property(lambda _: hook))
    monitor = Mock()
    monkeypatch.setattr(
        databricks, "_handle_deferrable_databricks_operator_execution", monitor
    )
    task.execute(context)
    hook.find_job_id_by_name.assert_called_once_with(task.job_name)
    hook.run_now.assert_called_once_with(
        {
            "job_id": JOB_ID,
            "job_parameters": task.job_parameters,
            "idempotency_token": task.idempotency_token,
        }
    )
    monitor.assert_called_once_with(task, hook, task.log, context)
    hook.repair_run.assert_not_called()
    hook.cancel_all_runs.assert_not_called()


def test_successful_workflow_is_not_repaired_or_resubmitted(monkeypatch):
    task, context = render_task()
    hook = Mock()
    monkeypatch.setattr(type(task), "_hook", property(lambda _: hook))
    task.execute_complete(context, terminal_event("SUCCESS", task.repair_run))
    assert hook.mock_calls == []


def test_submission_retry_reuses_the_parent_run_id_and_idempotency_token(monkeypatch):
    task, context = render_task()
    hook = Mock()
    hook.find_job_id_by_name.return_value = JOB_ID
    hook.run_now.return_value = RUN_ID
    monkeypatch.setattr(type(task), "_hook", property(lambda _: hook))
    monkeypatch.setattr(
        databricks, "_handle_deferrable_databricks_operator_execution", Mock()
    )
    task.execute(context)
    retry, retry_context = render_task()
    retry.execute(retry_context)
    assert hook.run_now.call_count == 2
    assert hook.run_now.call_args_list[0] == hook.run_now.call_args_list[1]
    assert task.run_id == retry.run_id == RUN_ID
    hook.repair_run.assert_not_called()
    hook.cancel_all_runs.assert_not_called()


def test_active_workflow_is_monitored_without_auto_repair(monkeypatch):
    task, context = render_task()
    hook = Mock()
    hook.find_job_id_by_name.return_value = JOB_ID
    hook.run_now.return_value = RUN_ID
    hook.get_job_id.return_value = JOB_ID
    hook.get_run_page_url.return_value = RUN_PAGE_URL
    hook.get_run.return_value = {
        "state": {
            "life_cycle_state": "RUNNING",
            "result_state": "",
            "state_message": "",
        }
    }
    monkeypatch.setattr(type(task), "_hook", property(lambda _: hook))
    defer = Mock()
    monkeypatch.setattr(task, "defer", defer)
    task.execute(context)
    defer.assert_called_once()
    trigger = defer.call_args.kwargs["trigger"]
    assert trigger.run_id == RUN_ID
    assert trigger.repair_run is False
    assert trigger.databricks_conn_id == "databricks_default"
    assert defer.call_args.kwargs["method_name"] == "execute_complete"
    hook.repair_run.assert_not_called()


@pytest.mark.parametrize("result", ["FAILED", "CANCELED", "TIMEDOUT"])
def test_failed_workflow_surfaces_failure_without_starting_another_run(
    monkeypatch, result
):
    task, context = render_task()
    hook = Mock()
    monkeypatch.setattr(type(task), "_hook", property(lambda _: hook))
    with pytest.raises(AirflowException, match="Job run failed"):
        task.execute_complete(context, terminal_event(result, task.repair_run))
    assert hook.mock_calls == []
