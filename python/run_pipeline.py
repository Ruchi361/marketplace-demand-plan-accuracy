"""Build the database, run the checks and save the analysis results.

Run:  python python/run_pipeline.py
"""
import re
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW, PROCESSED, SQL = ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "sql"
SOURCES = {
    "dim_sku": "dim_sku",
    "dim_channel": "dim_channel",
    "demand_plan": "demand_plan",
    "raw_daily_sales": "daily_sales",
}


class DataQualityError(RuntimeError):
    """Raised when a data quality check fails, so bad numbers are never published."""


def named_queries(text):
    """Split a SQL file into {name: query} using its '-- name:' lines."""
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2]))


def build(con):
    """Create tables, load the CSV files and build the fact table."""
    con.execute((SQL / "01_schema.sql").read_text())
    for table, file in SOURCES.items():
        path = RAW / f"{file}.csv"
        if not path.exists():
            raise FileNotFoundError(f"{path} not found. Run python/generate_data.py first.")
        con.execute(f"INSERT INTO {table} SELECT * FROM read_csv(?, header = true)", [str(path)])
    con.execute((SQL / "02_staging.sql").read_text())
    con.execute((SQL / "03_plan_vs_actual.sql").read_text())
    return con


def check_quality(con):
    """Run every check and stop if any of them fails."""
    result = con.execute((SQL / "04_data_quality.sql").read_text()).df()
    failed = result[result.failures > 0]
    if not failed.empty:
        raise DataQualityError("Data quality checks failed:\n" + failed.to_string(index=False))
    return result


def analyse(con):
    """Return each analysis query as a table."""
    queries = named_queries((SQL / "05_analysis.sql").read_text())
    return {name: con.execute(sql).df() for name, sql in queries.items()}


def main():
    PROCESSED.mkdir(parents=True, exist_ok=True)
    try:
        with duckdb.connect() as con:
            build(con)
            checks = check_quality(con)
            tables = {
                "cleaning_log": con.execute("FROM cleaning_log").df(),
                "fact_plan_vs_actual": con.execute(
                    "FROM fact_plan_vs_actual ORDER BY month, sku_id, channel_id"
                ).df(),
                **analyse(con),
            }
    except (FileNotFoundError, DataQualityError, duckdb.Error) as error:
        sys.exit(f"Pipeline stopped: {error}")

    for name, table in tables.items():
        table.convert_dtypes().to_csv(PROCESSED / f"{name}.csv", index=False, date_format="%Y-%m-%d")
    print(f"{len(checks)} data quality checks passed")
    print(f"{len(tables)} tables saved to data/processed")


if __name__ == "__main__":
    main()
