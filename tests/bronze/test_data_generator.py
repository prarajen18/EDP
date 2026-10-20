
# ======================================================================
# Cell 2
# ======================================================================
from pyspark.sql import SparkSession
from pyspark.sql.types import StringType, StructField, StructType

spark = SparkSession.builder.getOrCreate()

# ======================================================================
# Cell 3
# ======================================================================
def generate_workday_supervisory_orgs(base_path: str, dates: list[str]) -> None:
    """DATED_PLAIN_FILES sample: plain parquet, Hive-partitioned by
    wd_integration_date. partition_format="date" - a plain ISO date, no
    time component, so on the ingestion side partition_datetime_format can
    be left empty (a string sort already matches chronological order for
    values shaped like this).

    Args:
        base_path: Where to write the data, e.g.
            "abfss://landingzone@acct.dfs.core.windows.net/test/workday/supervisory_orgs".
        dates: Date strings, e.g. ["2026-09-13", "2026-09-14", "2026-09-15"].
            Each one is a full, independent snapshot - matching the real
            source's full-snapshot-per-partition behavior.
    """
    partition_format = "date"  # documents intent - see module docstring

    rows = []
    for date in dates:
        for i in range(5):
            rows.append((
                f"ORG{i:03d}", f"Supervisory Org {i}", f"MGR{i:03d}",
                f"CC{(i % 3):03d}", date,
            ))

    schema = StructType([
        StructField("supervisory_org_id", StringType()),
        StructField("supervisory_org_name", StringType()),
        StructField("manager_id", StringType()),
        StructField("cost_center", StringType()),
        StructField("wd_integration_date", StringType()),
    ])

    df = spark.createDataFrame(rows, schema)
    df.write.format("parquet").mode("overwrite").partitionBy("wd_integration_date").save(base_path)
    print(
        f"Wrote {len(rows)} rows across {len(dates)} wd_integration_date partitions "
        f"(partition_format={partition_format!r}) to {base_path}"
    )


def generate_servicemanager_person(base_path: str, load_dts_values: list[str]) -> None:
    """DATED_PLAIN_FILES sample: plain parquet, Hive-partitioned by
    LOAD_DTS - a full datetime WITH a timezone offset. partition_format=
    "datetime_with_offset" - on the ingestion side, this needs
    partition_datetime_format="%Y-%m-%dT%H:%M:%S%z" set explicitly, since a
    plain string sort does NOT reliably match chronological order once the
    offset itself changes (e.g. CEST +02:00 vs CET +01:00 across a DST
    transition).

    This also reproduces the URL-encoding behavior confirmed earlier:
    Spark's Hive partition-path writer percent-encodes ":" and "+" when
    building the physical folder name from a value shaped like this (e.g.
    "2026-09-16T02:00:00+02:00" becomes
    "LOAD_DTS=2026-09-16T02%3A00%3A00+02%3A00" on disk) - printed at the
    end so you can see it directly.

    Args:
        base_path: Where to write the data.
        load_dts_values: LOAD_DTS strings, e.g.
            ["2026-09-13T02:00:00+02:00", "2026-09-14T02:00:00+02:00",
             "2026-09-15T02:00:00+01:00"]  # last one simulates a DST transition
            Each one is a full, independent snapshot - matching the real
            source's full-snapshot-per-partition behavior.
    """
    partition_format = "datetime_with_offset"  # documents intent - see module docstring

    rows = []
    for load_dts in load_dts_values:
        for i in range(5):
            rows.append((
                f"P{i:04d}", f"FirstName{i}", f"LastName{i}", f"Dept{i % 3}", load_dts,
            ))

    schema = StructType([
        StructField("person_id", StringType()),
        StructField("first_name", StringType()),
        StructField("last_name", StringType()),
        StructField("department", StringType()),
        StructField("LOAD_DTS", StringType()),
    ])

    df = spark.createDataFrame(rows, schema)
    df.write.format("parquet").mode("overwrite").partitionBy("LOAD_DTS").save(base_path)
    print(
        f"Wrote {len(rows)} rows across {len(load_dts_values)} LOAD_DTS partitions "
        f"(partition_format={partition_format!r}) to {base_path}"
    )

    print("Actual physical partition folder names written (check for %3A / %2B encoding):")
    for entry in mssparkutils.fs.ls(base_path):  # noqa: F821 - Synapse notebook global
        if entry.name.startswith("LOAD_DTS="):
            print(f"  {entry.name}")


def generate_qualys_asset_details(base_path: str) -> None:
    """FLAT_DELTA sample: one continuously-current Delta table, internally
    Hive-partitioned by ACTIVE_F - a business-state flag (Y/N), not a
    delivery date. From the ingestion framework's point of view this is
    expected_layout="flat_delta" - no partition_format/partition_datetime_
    format concept applies here at all, since there's no date partitioning
    involved; watermark_column="EDL_LOAD_DATE" is the mechanism that fits
    this source instead (see README's "Watermark-based reading" section).

    Args:
        base_path: Where to write the table.
    """
    rows = []
    for i in range(20):
        active = "Y" if i % 4 != 0 else "N"  # mostly active, some inactive
        rows.append((
            f"ASSET{i:05d}", f"host{i:03d}.example.com", f"10.0.{i // 256}.{i % 256}",
            active, "2026-09-15T00:00:00+02:00",  # EDL_LOAD_DATE - a real watermark column
        ))

    schema = StructType([
        StructField("asset_id", StringType()),
        StructField("hostname", StringType()),
        StructField("ip_address", StringType()),
        StructField("ACTIVE_F", StringType()),
        StructField("EDL_LOAD_DATE", StringType()),
    ])

    df = spark.createDataFrame(rows, schema)
    df.write.format("delta").mode("overwrite").partitionBy("ACTIVE_F").save(base_path)
    print(f"Wrote {len(rows)} rows to {base_path} (partitioned by ACTIVE_F, not a date)")

# ======================================================================
# Cell 4
# ======================================================================
if __name__ == "__main__":
    # Fill in your actual landing zone paths, then run.
    storage_account = "adherencedatastoredfsdev"

    generate_workday_supervisory_orgs(
        base_path=f"abfss://landingzone@{storage_account}.dfs.core.windows.net/ingestionsource/workday/supervisory_orgs",
        dates=["2026-09-26", "2026-09-27", "2026-09-28"],
    )

    generate_servicemanager_person(
        base_path=f"abfss://landingzone@{storage_account}.dfs.core.windows.net/ingestionsource/servicemanager/smdm_person",
        load_dts_values=[
            "2026-09-26T02:00:00+02:00",  # CEST
            "2026-09-27T02:00:00+02:00",  # CEST
            "2026-09-28T02:00:00+01:00",  # CET
        ],
    )

    generate_qualys_asset_details(
        base_path=f"abfss://landingzone@{storage_account}.dfs.core.windows.net/ingestionsource/qualys/asset_details",
    )
