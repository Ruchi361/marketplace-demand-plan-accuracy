# Demand Plan Accuracy: Why Do Plans Miss?

> **All data is synthetic.** The company, products, channels, volumes and results are invented. Nothing here comes from an employer.

A consumer brand sells 20 products through 5 online channels. Each month it plans demand by product and channel, and buys stock against that plan. This project measures how far the plans miss, explains why, and shows which team should act.

![Dashboard mock-up](dashboard/images/dashboard_mockup.png)

## What I found

1. **The company total hides the problem.** Error is 5.8% for the whole company but 20.3% by product and channel, which is the level where stock is bought.
2. **The plan is not really too high.** It is 5.8% above sales, but only 0.8% above estimated demand. Stock-outs explain most of the gap, so cutting the plan would make shortages worse.
3. **Stock-outs are the largest fixable cause**, at 26.5% of total error and about 30,000 lost units.
4. **Some misses are only a channel shift.** When Marketplace A's fulfilled offer runs out, buyers move to the seller offer. Planning the two together cuts error there from 22.3% to 14.0%.
5. **Simple forecasts did not beat the plan.** The best one had 18.8% error against estimated demand, compared with 14.8% for the plan.

Finding 5 uses the 1,133 rows where every method could be compared.

## Recommendations

| Action | Owner | What to watch |
|---|---|---|
| Fix reorder points on products that keep running out, before changing the plan | Supply | Out-of-stock days, lost units |
| Plan Marketplace A as one total, then split it by offer | Planning | Error for the combined channel |
| Report error by product and channel, not only in total | Planning | WAPE and bias each month |
| Replace the launch plan with real sales after the first few weeks | Category | Error in launch months 1 to 3 |
| Keep the current planning process; use the in-stock forecast as a cross-check | Planning | Rows where the two differ widely |

**Risk:** lost units are an estimate. Agree the method with the supply team before using it to set targets.

## How it works

```mermaid
flowchart LR
    A[Synthetic CSV files] --> B[Staging<br/>clean and deduplicate]
    B --> C[Plan vs actual<br/>one row per product, channel, month]
    C --> D{Data quality<br/>checks}
    D -->|pass| E[SQL analysis]
    D -->|fail| F[Stop the run]
    C --> G[Forecast backtest<br/>Pandas]
    E --> H[Dashboard mock-up]
    G --> I[Forecast scores]
```

**Tools:** SQL (DuckDB), Python (Pandas, NumPy, Matplotlib), pytest. DuckDB runs on a laptop with no account, and its SQL is close to BigQuery's. See [architecture](docs/architecture.md) for the differences.

## Project structure

```text
marketplace-demand-plan-accuracy/
├── README.md
├── requirements.txt
├── data/
│   ├── raw/                        synthetic input files
│   └── processed/                  results created by the pipeline
├── sql/
│   ├── 01_schema.sql               tables, keys and constraints
│   ├── 02_staging.sql              cleaning and deduplication
│   ├── 03_plan_vs_actual.sql       fact table and root cause rules
│   ├── 04_data_quality.sql         checks that stop a bad run
│   └── 05_analysis.sql             eight business questions
├── python/
│   ├── generate_data.py            creates the synthetic data
│   ├── run_pipeline.py             builds, checks and saves results
│   ├── forecast_backtest.py        compares the plan with simple forecasts
│   └── make_charts.py              draws the dashboard mock-up
├── notebooks/
│   └── exploratory_analysis.ipynb
├── dashboard/
│   ├── dashboard_documentation.md  layout, measures and filters
│   └── images/
├── docs/
│   ├── architecture.md
│   └── business_logic.md
└── tests/
    └── test_pipeline.py
```

## Run it

Needs Python 3.11 or later.

```bash
pip install -r requirements.txt
python python/generate_data.py
python python/run_pipeline.py
python python/forecast_backtest.py
python python/make_charts.py
pytest
```

## Data

| File | Rows | One row is | Key |
|---|---|---|---|
| `dim_sku.csv` | 20 | a product | `sku_id` |
| `dim_channel.csv` | 5 | a sales channel | `channel_id` |
| `demand_plan.csv` | 3,429 | one plan version for a product, channel and month | `plan_issue_date`, `target_month`, `sku_id`, `channel_id` |
| `daily_sales.csv` | 51,870 | a day's sales and stock status, with faults added | none until cleaned |
| `planted_events.csv` | 212 | an event placed in the data on purpose | `sku_id`, `channel_id`, `month` |

The sales file includes repeated rows, late corrections, badly formatted codes, unknown products and missing values, so the cleaning step has real work to do.

## SQL to look at

| Technique | Where | Used to |
|---|---|---|
| `ROW_NUMBER` with `QUALIFY` | `02_staging.sql` | keep the latest correction for each day |
| `CROSS JOIN` spine | `03_plan_vs_actual.sql` | make missing plans visible |
| Window `SUM` minus own value | `03_plan_vs_actual.sql` | find sales lost by the paired channel |
| Rolling window and `LAG` | `05_analysis.sql` | track accuracy over time |
| Gaps and islands | `05_analysis.sql` | find products that miss several months in a row |

## Limitations

- The root cause rules are tested on events I placed in the data. They will do worse on real data, where causes overlap.
- The synthetic plans were built from the true demand pattern plus random error. That favours the plan over the forecasts, so finding 5 may not hold elsewhere.
- Lost units assume an out-of-stock day would have sold the average of that month's in-stock days.
- Price, promotions and ad spend are not included.

## Next steps

- Add promotions, to split "demand above plan" into planned and unplanned
- Test a seasonal forecast once two full years of history exist
- Build the dashboard in Power BI or Looker Studio
