from pathlib import Path
from runpy import run_path
from unittest.mock import Mock

import pytest

import main

SCRIPT = Path(__file__).resolve().parents[1] / "run_pipeline.py"


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent / "src"))
    namespace = run_path(str(SCRIPT))
    execute = Mock()
    monkeypatch.setattr(main, "main", execute)
    return namespace["run_pipeline"], execute


@pytest.mark.parametrize(
    "config_key,pipeline",
    [
        ("bronze-example-order-v2", "bronze_example_order"),
        ("silver-example-user-v2", "silver_example_user"),
        ("gold-example-customer-orders-v2", "gold_example_customer_orders"),
    ],
)
def test_runner_delegates_one_config_with_unchanged_inputs(
    runner, monkeypatch, config_key, pipeline
):
    run, execute = runner
    settings = {
        "CONFIG_KEY": config_key,
        "ENVIRONMENT": "dev",
        "WINDOW_START": "2026-12-01T00:00:00Z",
        "WINDOW_END": "2026-12-02T00:00:00Z",
        "BATCH_ID": "engineer_manual_1",
    }
    for name, value in settings.items():
        monkeypatch.setitem(run.__globals__, name, value)

    run()

    execute.assert_called_once_with(
        pipeline=pipeline,
        **{name.lower(): value for name, value in settings.items()},
    )


def test_runner_rejects_unknown_config_before_execution(runner, monkeypatch):
    run, execute = runner
    monkeypatch.setitem(run.__globals__, "CONFIG_KEY", "missing-config")

    with pytest.raises(ValueError, match="Unknown config key: missing-config"):
        run()

    execute.assert_not_called()


def test_runner_propagates_execution_failure(runner):
    run, execute = runner
    execute.side_effect = ValueError("Pipeline validation failed")

    with pytest.raises(ValueError, match="Pipeline validation failed"):
        run()


def test_runner_requires_source_checkout(runner, monkeypatch, tmp_path):
    run, execute = runner
    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(run.__globals__, "__file__", str(tmp_path / "run_pipeline.py"))

    with pytest.raises(FileNotFoundError, match="Source checkout not found"):
        run()

    execute.assert_not_called()


def test_runner_finds_checkout_from_working_directory_without_file_path(
    runner, monkeypatch
):
    run, execute = runner
    monkeypatch.delitem(run.__globals__, "__file__", raising=False)
    monkeypatch.chdir(SCRIPT.parent)

    run()

    execute.assert_called_once_with(
        pipeline="bronze_example_order",
        config_key="bronze-example-order-v2",
        environment="dev",
        window_start="2026-11-25T00:00:00Z",
        window_end="2026-11-26T00:00:00Z",
        batch_id="manual_example_order",
    )
