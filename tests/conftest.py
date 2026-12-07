from dataclasses import asdict

import pytest

from runtime import DeploymentSettings, RunParameters


@pytest.fixture
def settings():
    return DeploymentSettings("dev")


@pytest.fixture
def run_parameters():
    return RunParameters.from_strings(
        "2026-11-25T00:00:00Z", "2026-11-26T00:00:00Z", "run_batch"
    )


@pytest.fixture
def task_parameters(settings, run_parameters):
    return {
        "pipeline": "bronze_example_order",
        "config_key": "bronze-example-order-v2",
        **asdict(settings),
        "window_start": run_parameters.window_start.isoformat(),
        "window_end": run_parameters.window_end.isoformat(),
        "batch_id": run_parameters.batch_id,
    }


@pytest.fixture
def cli_arguments(task_parameters):
    return [
        argument
        for name, value in task_parameters.items()
        for argument in (f"--{name}", value)
    ]
