"""Bronze Auto Loader streams and error quarantine for edge-produced Parquet."""

import sys
from pathlib import Path

import dlt
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import col

spark = SparkSession.builder.getOrCreate()
sys.path.append(spark.conf.get("procurelens.src_path"))

from procurelens.quality.expectations import expectations, load_contract  # noqa: E402

CONTRACTS = Path(spark.conf.get("procurelens.contracts_path"))
LANDING = spark.conf.get("procurelens.landing_path")


def register_table(table: str, source: str, filename: str, contract_file: str) -> None:
    """Register one unfiltered input view and two independent streaming sinks."""
    checks = expectations(load_contract(CONTRACTS / contract_file))
    invalid = " OR ".join(
        f"NOT COALESCE(({predicate}), FALSE)" for predicate in checks["error"].values()
    ) or "FALSE"
    input_view = f"{table}_landing"

    @dlt.view(name=input_view)
    def landing_rows() -> DataFrame:
        return (
            spark.readStream.format("cloudFiles")
            .option("cloudFiles.format", "parquet")
            .option("cloudFiles.partitionColumns", "load_date")
            .option("pathGlobFilter", filename)
            .load(f"{LANDING}/{source}/")
            .withColumn("load_date", col("load_date").cast("date"))
        )

    @dlt.table(name=table, table_properties={"layer": "bronze"})
    @dlt.expect_all_or_drop(checks["error"])
    @dlt.expect_all(checks["warn"])
    def valid_rows() -> DataFrame:
        return dlt.read_stream(input_view)

    @dlt.table(name=f"{table}_quarantine", table_properties={"layer": "bronze"})
    def quarantine_rows() -> DataFrame:
        return dlt.read_stream(input_view).where(invalid)


register_table("decp_award_lines", "decp", "decp.parquet", "decp.yml")
register_table("ted_notices", "ted", "notices_raw.parquet", "ted_notices.yml")
register_table("ted_winners", "ted", "winners.parquet", "ted_winners.yml")
