"""Test whether simple forecasts would have beaten the plan.

For every month in 2025, each forecast uses only sales dated on or before the day
the plan was issued (the 20th of the month before). Later data is never used.

Run after run_pipeline.py:  python python/forecast_backtest.py
"""
import duckdb
import numpy as np
import pandas as pd

from run_pipeline import PROCESSED, build

METHODS = {
    # name: (days of history, use in-stock days only)
    "last_30_days": (30, False),
    "last_60_days": (60, False),
    "last_60_days_in_stock": (60, True),
}
MIN_DAYS = 14  # below this there is too little history to forecast from
KEYS = ["sku_id", "channel_id"]


def daily_rate(history, cutoff, days, in_stock_only):
    """Average daily units over the window ending on the cut-off date."""
    window = history[(history.date > cutoff - pd.Timedelta(days=days)) & (history.date <= cutoff)]
    if in_stock_only:
        window = window[window.is_in_stock]
    stats = window.groupby(KEYS).units_sold.agg(["mean", "count"])
    return stats["mean"].where(stats["count"] >= MIN_DAYS)


def backtest(sales, fact):
    """Return one row per SKU, channel and month with the plan and every forecast."""
    results = []
    for month, actual in fact.groupby("month"):
        cutoff = month - pd.DateOffset(months=1) + pd.Timedelta(days=19)
        frame = actual.set_index(KEYS)[["month", "planned_units", "actual_units", "est_lost_units"]].copy()
        for name, (days, in_stock_only) in METHODS.items():
            frame[name] = daily_rate(sales, cutoff, days, in_stock_only) * month.days_in_month
        results.append(frame.reset_index())
    out = pd.concat(results, ignore_index=True)
    # Demand is what would have sold with full stock, so stock-outs do not reward low forecasts.
    out["est_demand_units"] = out.actual_units + out.est_lost_units
    # Compare every method on exactly the same rows.
    return out.dropna(subset=["planned_units", *METHODS]).reset_index(drop=True)


def score(results):
    """WAPE and bias of each method against estimated demand and against sales."""
    rows = []
    for name in ["planned_units", *METHODS]:
        row = {"method": "current_plan" if name == "planned_units" else name, "rows": len(results)}
        for label, target in {"demand": "est_demand_units", "sales": "actual_units"}.items():
            error = results[name] - results[target]
            row[f"wape_vs_{label}_pct"] = round(100 * np.abs(error).sum() / results[target].sum(), 1)
            row[f"bias_vs_{label}_pct"] = round(100 * error.sum() / results[target].sum(), 1)
        rows.append(row)
    return pd.DataFrame(rows).sort_values("wape_vs_demand_pct").reset_index(drop=True)


def main():
    with duckdb.connect() as con:
        build(con)
        sales = con.execute("FROM stg_daily_sales").df()
        fact = con.execute("FROM fact_plan_vs_actual").df()
    results = backtest(sales, fact)
    table = score(results)
    table.to_csv(PROCESSED / "forecast_scores.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
