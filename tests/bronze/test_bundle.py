import re
import shlex
from pathlib import Path
from unittest.mock import patch

import yaml

from bronze import ingest_bronze

ROOT = Path(__file__).parents[2]


def test_bronze_job_path_and_parameter_contract() -> None:
    jobs = {}
    for path in (ROOT / "resources").glob("*.yml"):
        jobs.update(yaml.safe_load(path.read_text())["resources"]["jobs"])

    assert set(jobs) == {"bronze", "silver", "gold"}
    job = jobs["bronze"]
    assert job["name"] == "${var.product_key}-${bundle.target}-bronze"
    assert job["max_concurrent_runs"] == 1
    assert "schedule" not in job
    task = job["tasks"][0]["spark_python_task"]
    script = (ROOT / "resources" / task["python_file"]).resolve()
    assert script == ROOT / "src/bronze/ingest_bronze.py"
    assert script.is_file()
    assert task["parameters"] == [
        "--source-path",
        "{{job.parameters.source_path}}",
        "--target-table",
        "{{job.parameters.target_table}}",
    ]
    assert {parameter["name"] for parameter in job["parameters"]} == {
        "product_key",
        "environment",
        "source_path",
        "target_table",
    }


def test_bronze_runtime_is_one_script() -> None:
    assert sorted((ROOT / "src/bronze").rglob("*.py")) == [
        ROOT / "src/bronze/ingest_bronze.py"
    ]


def test_documented_example_uses_the_live_cli() -> None:
    readme = (ROOT / "README.md").read_text()
    example = re.search(
        r"```bash\npython src/bronze/ingest_bronze.py (.*?)\n```",
        readme,
        re.DOTALL,
    )
    assert example is not None
    arguments = shlex.split(example.group(1).replace("\\\n", ""))
    with (
        patch("sys.argv", ["ingest_bronze.py", *arguments]),
        patch.object(ingest_bronze, "run_ingestion") as run,
        patch.object(ingest_bronze, "SparkSession"),
    ):
        ingest_bronze.main()

    assert run.call_args.args[:2] == (
        "abfss://landing@storage.dfs.core.windows.net/customers",
        "product_dev.raw.customers",
    )
    for target in re.findall(r"\]\((src/bronze/[^)]+|resources/[^)]+)\)", readme):
        assert (ROOT / target).is_file(), target
