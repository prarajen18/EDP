import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock

SOURCE_ROOT = str(Path(__file__).parents[2] / "src")
if SOURCE_ROOT not in sys.path:
    sys.path.insert(0, SOURCE_ROOT)

if "pyspark" not in sys.modules:
    pyspark = ModuleType("pyspark")
    pyspark.__path__ = []
    sql = ModuleType("pyspark.sql")
    sql.__path__ = []

    class SparkSessionStub:
        builder = MagicMock()

    sql.SparkSession = SparkSessionStub
    pyspark.sql = sql
    sys.modules["pyspark"] = pyspark
    sys.modules["pyspark.sql"] = sql
