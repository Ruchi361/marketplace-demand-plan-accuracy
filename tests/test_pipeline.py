"""Tests for the data model, the root cause rules and the forecast backtest.

Run from the project folder:  pytest
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from forecast_backtest import backtest, daily_rate, score  # noqa: E402
from run_pipeline import DataQualityError, analyse, build, check_quality  # noqa: E402


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect()
    build(connection)
    yield connection
    connection.close()


@pytest.fixture(scope="module")
def fact(con):
    return con.execute("FROM fact_plan_vs_actual").df()


def test_quality_checks_pass(con):
    assert (check_quality(con).failures == 0).all()


def test_quality_check_catches_a_duplicate(con):
    con.execute("BEGIN")
    try:
        con.execute("INSERT INTO stg_daily_sales SELECT * FROM stg_daily_sales LIMIT 1")
        with pytest.raises(DataQualityError):
            check_quality(con)
    finally:
        con.execute("ROLLBACK")


def test_sales_match_an_independent_pandas_total(fact):
    """Repeat the cleaning in Pandas. Both routes must give the same units."""
    raw = pd.read_csv(ROOT / "data/raw/daily_sales.csv", parse_dates=["date", "loaded_at"])
    skus = pd.read_csv(ROOT / "data/raw/dim_sku.csv")
    raw["sku_id"] = raw.sku_id.str.strip().str.upper()
    clean = (
        raw[raw.sku_id.isin(skus.sku_id)]
        .sort_values("loaded_at", kind="stable")
        .drop_duplicates(["date", "sku_id", "channel_id"], keep="last")
    )
    assert fact.actual_units.sum() == clean[clean.date >= "2025-01-01"].units_sold.sum()


def test_latest_correction_is_kept(con):
    wrong = con.execute("""
        SELECT COUNT(*)
        FROM (
            SELECT date, UPPER(TRIM(sku_id)) AS sku_id, channel_id,
                   ARG_MAX(units_sold, loaded_at) AS latest_units
            FROM raw_daily_sales
            GROUP BY 1, 2, 3
            HAVING COUNT(DISTINCT loaded_at) > 1
        ) AS r
        INNER JOIN stg_daily_sales AS s USING (date, sku_id, channel_id)
        WHERE s.units_sold <> r.latest_units
    """).fetchone()[0]
    assert wrong == 0


def test_only_the_one_month_ahead_plan_is_used(con):
    wrong = con.execute("""
        SELECT COUNT(*)
        FROM fact_plan_vs_actual AS f
        INNER JOIN demand_plan AS p
            ON p.target_month = f.month AND p.sku_id = f.sku_id AND p.channel_id = f.channel_id
        WHERE p.plan_issue_date = f.month - INTERVAL 1 MONTH + INTERVAL 19 DAY
          AND p.planned_units <> f.planned_units
    """).fetchone()[0]
    assert wrong == 0


def test_missing_plans_are_visible(fact):
    events = pd.read_csv(ROOT / "data/raw/planted_events.csv")
    assert (fact.root_cause == "NO_PLAN").sum() == (events.event == "MISSING_PLAN").sum()


def test_wape_matches_a_hand_calculation(con, fact):
    january = fact[(fact.month == "2025-01-01") & fact.planned_units.notna()]
    expected = 100 * (january.actual_units - january.planned_units).abs().sum() / january.actual_units.sum()
    reported = analyse(con)["monthly_accuracy"].wape_pct.iloc[0]
    assert reported == pytest.approx(expected, abs=0.051)


def test_repeated_misses_match_a_simple_loop(con, fact):
    """Check the gaps-and-islands query against a plain loop."""
    misses = fact[~fact.root_cause.isin(["ON_PLAN", "NO_PLAN"])]
    runs = 0
    for _, group in misses.groupby(["sku_id", "channel_id", misses.deviation_units > 0]):
        months = sorted(group.month.dt.month)
        length = 1
        for previous, current in zip(months, months[1:] + [99]):
            if current == previous + 1:
                length += 1
            else:
                runs += length >= 2
                length = 1
    assert len(analyse(con)["repeated_misses"]) == runs


@pytest.mark.parametrize("event, cause", [
    ("STOCK_OUT", "STOCK_OUT"),
    ("DEMAND_SPIKE", "DEMAND_ABOVE_PLAN"),
    ("DEMAND_DROP", "DEMAND_BELOW_PLAN"),
])
def test_rules_find_most_planted_events(fact, event, cause):
    events = pd.read_csv(ROOT / "data/raw/planted_events.csv", parse_dates=["month"])
    merged = events[events.event == event].merge(fact, on=["sku_id", "channel_id", "month"])
    assert (merged.root_cause == cause).mean() >= 0.9


def test_forecast_ignores_sales_after_the_cutoff():
    cutoff = pd.Timestamp("2025-01-20")
    history = pd.DataFrame({
        "date": pd.date_range("2024-12-01", "2025-02-28"),
        "sku_id": "A", "channel_id": "B", "is_in_stock": True,
    })
    history["units_sold"] = (history.date > cutoff) * 1000 + 10
    assert daily_rate(history, cutoff, 30, False).iloc[0] == 10


def test_every_method_is_scored_on_the_same_rows(con, fact):
    results = backtest(con.execute("FROM stg_daily_sales").df(), fact)
    assert results.notna().all().all()
    assert score(results).rows.nunique() == 1
