"""Examples are validated on real Spark when it is available."""

from decimal import Decimal
from unittest.mock import Mock

import pytest

from pipelines.bronze.example_order import source as orders_source
from pipelines.bronze.example_user import source as users_source
from pipelines.gold.example_customer_orders import transformation as gold
from pipelines.silver.example_order import transformation as silver_order
from pipelines.silver.example_user import transformation as silver_user


def test_mock_sources_have_referentially_consistent_expected_totals():
    spark = Mock()
    orders_source.generate(spark)
    orders = spark.createDataFrame.call_args.args[0]
    users_source.generate(spark)
    users = spark.createDataFrame.call_args.args[0]
    assert {order[1] for order in orders} <= {user[0] for user in users}
    assert sum(order[2] for order in orders if order[1] == "u1") == Decimal("20.00")
    assert sum(order[1] == "u1" for order in orders) == 2


@pytest.fixture(scope="module")
def spark():
    pyspark = pytest.importorskip("pyspark.sql")
    session = (
        pyspark.SparkSession.builder.master("local[1]")
        .appName("medallion-example-test")
        .getOrCreate()
    )
    yield session
    session.stop()


def test_silver_validation_and_gold_aggregation_on_spark(spark):
    orders = orders_source.generate(spark)["orders"]
    users = users_source.generate(spark)["users"]
    silver_order.validate({"orders": orders})
    silver_user.validate({"users": users})
    inputs = {"orders": orders, "users": users}
    gold.validate_inputs(inputs)
    rows = gold.transform(inputs)["customer_orders"].orderBy("user_id").collect()
    assert [(row.user_id, row.order_count, row.total_amount) for row in rows] == [
        ("u1", 2, Decimal("20.00")),
        ("u2", 1, Decimal("5.00")),
    ]


def test_silver_rejects_bad_rows_and_gold_rejects_unknown_users(spark):
    orders = orders_source.generate(spark)["orders"]
    users = users_source.generate(spark)["users"]
    with pytest.raises(ValueError, match="Duplicate"):
        silver_order.validate({"orders": orders.unionByName(orders.limit(1))})
    with pytest.raises(ValueError, match="Null"):
        silver_user.validate(
            {"users": spark.createDataFrame([("u3", None)], users.schema)}
        )
    with pytest.raises(ValueError, match="Negative"):
        silver_order.validate(
            {
                "orders": spark.createDataFrame(
                    [("o4", "u1", Decimal("-1"))], orders.schema
                )
            }
        )
    with pytest.raises(ValueError, match="existing user"):
        gold.validate_inputs(
            {
                "orders": spark.createDataFrame(
                    [("o4", "unknown", Decimal("1"))], orders.schema
                ),
                "users": users,
            }
        )
