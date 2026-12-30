# Architecture

## Data model

```mermaid
erDiagram
    DIM_SKU ||--o{ DEMAND_PLAN : "planned in"
    DIM_CHANNEL ||--o{ DEMAND_PLAN : "planned for"
    DIM_SKU ||--o{ STG_DAILY_SALES : "sold in"
    DIM_CHANNEL ||--o{ STG_DAILY_SALES : "sold through"
    DIM_SKU ||--o{ FACT_PLAN_VS_ACTUAL : ""
    DIM_CHANNEL ||--o{ FACT_PLAN_VS_ACTUAL : ""
    FACT_PLAN_VS_ACTUAL {
        date month PK
        varchar sku_id PK
        varchar channel_id PK
        int planned_units
        int actual_units
        int out_of_stock_days
        double est_lost_units
        varchar root_cause
    }
```

## Steps

| Step | File | Result |
|---|---|---|
| Load | `run_pipeline.py`, `01_schema.sql` | raw tables with keys checked on load |
| Clean | `02_staging.sql` | one trusted row per day, product and channel |
| Model | `03_plan_vs_actual.sql` | one row per month, product and channel |
| Check | `04_data_quality.sql` | nine checks; any failure stops the run before files are saved |
| Analyse | `05_analysis.sql` | one CSV file per business question |
| Test forecasts | `forecast_backtest.py` | error for the plan and three forecasts |

## Choices

| Choice | Why | Alternative considered |
|---|---|---|
| Root cause rules in SQL | Planners can read and challenge each rule | A trained model, but there are no labelled causes in real life |
| Backtest in Pandas | Moving cut-off dates are easier to read and test in Python | SQL with date ranges |
| Rebuild everything on each run | The data is small, so there is no risk of stale rows | Incremental loads, needed at larger scale |
| `ROW_NUMBER` for repeated rows | Keeps the latest correction | `DISTINCT` would keep both the wrong and corrected rows |
| Spine from `CROSS JOIN` | A missing plan becomes a visible row | An inner join would hide it |

## Moving to BigQuery

| DuckDB | BigQuery |
|---|---|
| `DATE_TRUNC('month', date)` | `DATE_TRUNC(date, MONTH)` |
| `DATE_DIFF('month', start, end)` | `DATE_DIFF(end, start, MONTH)` |
| `COUNT(*) FILTER (WHERE x)` | `COUNTIF(x)` |
| `generate_series(...)` | `UNNEST(GENERATE_DATE_ARRAY(...))` |
| `month - TO_MONTHS(n)` | `DATE_SUB(month, INTERVAL n MONTH)` |

At larger scale I would partition daily sales by `date` and cluster it by `channel_id` and `sku_id`. I would also reload only the last few days with `MERGE`, because corrections arrive late.
