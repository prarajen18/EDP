import importlib
import sys
from types import ModuleType
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def extract_modules(monkeypatch):
    """Mock runtime-provided collaborators only, scoped to each test."""
    modules = {
        name: ModuleType(name)
        for name in (
            "pyspark",
            "pyspark.sql",
            "pyspark.sql.functions",
            "delta",
            "delta.tables",
        )
    }
    modules["pyspark.sql"].DataFrame = MagicMock()
    modules["pyspark.sql"].SparkSession = MagicMock()
    modules["pyspark.sql"].functions = MagicMock()
    modules["delta.tables"].DeltaTable = MagicMock()
    modules["delta.tables"].DeltaTable.isDeltaTable.return_value = False
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    for name in ("shared.load", "shared.load.load"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.delitem(sys.modules, "shared.transform.runner", raising=False)
    for name in ("extractor", "control_table", "orchestrator"):
        monkeypatch.delitem(sys.modules, f"shared.extract.{name}", raising=False)
    yield (
        importlib.import_module("shared.extract.extractor"),
        importlib.import_module("shared.extract.orchestrator"),
    )
    for name in ("extractor", "control_table", "orchestrator"):
        sys.modules.pop(f"shared.extract.{name}", None)
    for name in ("shared.load.load", "shared.load"):
        sys.modules.pop(name, None)
    sys.modules.pop("shared.transform.runner", None)
