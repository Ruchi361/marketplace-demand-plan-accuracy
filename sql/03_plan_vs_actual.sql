-- One row per SKU, channel and month in 2025, comparing sales with the plan
-- issued one month earlier. Later revisions are ignored, because buying decisions
-- were made on the earlier plan.
CREATE TABLE fact_plan_vs_actual AS
WITH months AS (
    SELECT CAST(month AS DATE) AS month
    FROM generate_series(DATE '2025-01-01', DATE '2025-12-01', INTERVAL 1 MONTH) AS t(month)
),
spine AS (
    -- Every combination that should exist, so missing plans show up as gaps.
    SELECT m.month, s.sku_id, c.channel_id
    FROM months AS m
    CROSS JOIN dim_sku AS s
    CROSS JOIN dim_channel AS c
    WHERE m.month >= DATE_TRUNC('month', s.launch_date)
),
monthly_sales AS (
    SELECT
        CAST(DATE_TRUNC('month', date) AS DATE) AS month,
        sku_id,
        channel_id,
        SUM(units_sold) AS actual_units,
        COUNT(*) FILTER (WHERE NOT is_in_stock) AS out_of_stock_days,
        AVG(units_sold) FILTER (WHERE is_in_stock) AS in_stock_daily_rate
    FROM stg_daily_sales
    GROUP BY 1, 2, 3
),
lag_1_plan AS (
    SELECT target_month AS month, sku_id, channel_id, planned_units
    FROM demand_plan
    WHERE DATE_DIFF('month', plan_issue_date, target_month) = 1
),
joined AS (
    SELECT
        sp.month,
        sp.sku_id,
        sp.channel_id,
        c.channel_group,
        s.unit_price,
        DATE_DIFF('month', s.launch_date, sp.month) < 3 AS is_launch_period,
        p.planned_units,
        COALESCE(a.actual_units, 0) AS actual_units,
        COALESCE(a.out_of_stock_days, 0) AS out_of_stock_days,
        ROUND(COALESCE(a.out_of_stock_days * a.in_stock_daily_rate, 0)) AS est_lost_units
    FROM spine AS sp
    INNER JOIN dim_sku AS s USING (sku_id)
    INNER JOIN dim_channel AS c USING (channel_id)
    LEFT JOIN monthly_sales AS a USING (month, sku_id, channel_id)
    LEFT JOIN lag_1_plan AS p USING (month, sku_id, channel_id)
),
measured AS (
    SELECT
        *,
        actual_units - planned_units AS deviation_units,
        ABS(actual_units - planned_units) AS abs_error_units,
        -- Units lost by the other channels on the same site in the same month.
        SUM(est_lost_units) OVER (PARTITION BY month, sku_id, channel_group)
            - est_lost_units AS sibling_lost_units
    FROM joined
)
SELECT
    *,
    -- Rules run top to bottom and the first match wins. See docs/business_logic.md.
    CASE
        WHEN planned_units IS NULL THEN 'NO_PLAN'
        WHEN abs_error_units < 30 OR abs_error_units < 0.20 * planned_units THEN 'ON_PLAN'
        WHEN deviation_units < 0 AND est_lost_units >= 0.5 * abs_error_units THEN 'STOCK_OUT'
        WHEN deviation_units > 0 AND sibling_lost_units >= 0.5 * abs_error_units THEN 'CHANNEL_SHIFT'
        WHEN deviation_units < 0 AND is_launch_period THEN 'LAUNCH_OVERPLANNED'
        WHEN deviation_units > 0 THEN 'DEMAND_ABOVE_PLAN'
        ELSE 'DEMAND_BELOW_PLAN'
    END AS root_cause
FROM measured;
