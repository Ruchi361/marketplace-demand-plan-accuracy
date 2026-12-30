-- Each query answers one business question. The pipeline saves each result to
-- data/processed/<name>.csv using the "name" line above the query.
-- Rows without a plan are left out of accuracy measures and reported separately.

-- name: monthly_accuracy
-- Is the plan getting better? WAPE and bias by month, with a rolling 3-month WAPE.
WITH monthly AS (
    SELECT
        month,
        SUM(planned_units) AS planned_units,
        SUM(actual_units) AS actual_units,
        SUM(abs_error_units) AS abs_error_units
    FROM fact_plan_vs_actual
    WHERE planned_units IS NOT NULL
    GROUP BY month
)
SELECT
    month,
    planned_units,
    actual_units,
    ROUND(100.0 * abs_error_units / actual_units, 1) AS wape_pct,
    ROUND(100.0 * (planned_units - actual_units) / actual_units, 1) AS bias_pct,
    ROUND(100.0 * SUM(abs_error_units) OVER last_3 / SUM(actual_units) OVER last_3, 1) AS rolling_3m_wape_pct,
    ROUND(100.0 * abs_error_units / actual_units
        - LAG(100.0 * abs_error_units / actual_units) OVER (ORDER BY month), 1) AS wape_change_pts
FROM monthly
WINDOW last_3 AS (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
ORDER BY month;

-- name: accuracy_by_grain
-- Does the total hide the problem? The same error measured at three levels.
WITH by_sku AS (
    SELECT month, sku_id, SUM(planned_units) AS p, SUM(actual_units) AS a
    FROM fact_plan_vs_actual WHERE planned_units IS NOT NULL GROUP BY 1, 2
),
by_month AS (
    SELECT month, SUM(p) AS p, SUM(a) AS a FROM by_sku GROUP BY 1
)
SELECT 1 AS sort_order, 'Company total' AS grain, ROUND(100.0 * SUM(ABS(a - p)) / SUM(a), 1) AS wape_pct FROM by_month
UNION ALL
SELECT 2, 'SKU', ROUND(100.0 * SUM(ABS(a - p)) / SUM(a), 1) FROM by_sku
UNION ALL
SELECT 3, 'SKU and channel', ROUND(100.0 * SUM(abs_error_units) / SUM(actual_units), 1)
FROM fact_plan_vs_actual WHERE planned_units IS NOT NULL
ORDER BY sort_order;

-- name: accuracy_by_plan_lag
-- How much does planning closer to the month help?
SELECT
    DATE_DIFF('month', p.plan_issue_date, p.target_month) AS months_ahead,
    ROUND(100.0 * SUM(ABS(f.actual_units - p.planned_units)) / SUM(f.actual_units), 1) AS wape_pct,
    ROUND(100.0 * SUM(p.planned_units - f.actual_units) / SUM(f.actual_units), 1) AS bias_pct
FROM demand_plan AS p
INNER JOIN fact_plan_vs_actual AS f
    ON f.month = p.target_month AND f.sku_id = p.sku_id AND f.channel_id = p.channel_id
GROUP BY 1
ORDER BY 1;

-- name: root_cause_summary
-- Why do plans miss, and how much does each cause matter?
SELECT
    root_cause,
    COUNT(*) AS cells,
    SUM(abs_error_units) AS error_units,
    ROUND(100.0 * SUM(abs_error_units) / SUM(SUM(abs_error_units)) OVER (), 1) AS share_of_error_pct,
    SUM(est_lost_units) AS est_lost_units,
    SUM(est_lost_units * unit_price) AS est_lost_sales_value
FROM fact_plan_vs_actual
GROUP BY root_cause
ORDER BY error_units DESC NULLS LAST;

-- name: channel_accuracy
-- Where is the error? Accuracy and largest cause by channel.
WITH cause_rank AS (
    SELECT channel_id, root_cause
    FROM fact_plan_vs_actual
    WHERE root_cause NOT IN ('ON_PLAN', 'NO_PLAN')
    GROUP BY 1, 2
    QUALIFY ROW_NUMBER() OVER (PARTITION BY channel_id ORDER BY SUM(abs_error_units) DESC, root_cause) = 1
)
SELECT
    c.channel_name,
    ROUND(100.0 * SUM(f.abs_error_units) / SUM(f.actual_units), 1) AS wape_pct,
    ROUND(100.0 * SUM(f.planned_units - f.actual_units) / SUM(f.actual_units), 1) AS bias_pct,
    ANY_VALUE(r.root_cause) AS largest_cause
FROM fact_plan_vs_actual AS f
INNER JOIN dim_channel AS c USING (channel_id)
LEFT JOIN cause_rank AS r USING (channel_id)
WHERE f.planned_units IS NOT NULL
GROUP BY c.channel_name
ORDER BY wape_pct DESC;

-- name: sku_pareto
-- Which SKUs should planners review first? Running share of total error.
WITH sku_error AS (
    SELECT sku_id, SUM(abs_error_units) AS error_units
    FROM fact_plan_vs_actual
    GROUP BY 1
)
SELECT
    RANK() OVER (ORDER BY e.error_units DESC) AS error_rank,
    e.sku_id,
    s.sku_name,
    e.error_units,
    ROUND(100.0 * SUM(e.error_units) OVER (ORDER BY e.error_units DESC, e.sku_id)
        / SUM(e.error_units) OVER (), 1) AS running_share_pct
FROM sku_error AS e
INNER JOIN dim_sku AS s USING (sku_id)
ORDER BY error_rank, e.sku_id;

-- name: repeated_misses
-- Which SKU and channel pairs missed in the same direction for 2 or more months in
-- a row? Consecutive months share the same island date (gaps and islands).
WITH misses AS (
    SELECT
        sku_id, channel_id, month, abs_error_units,
        SIGN(deviation_units) AS direction
    FROM fact_plan_vs_actual
    WHERE root_cause NOT IN ('ON_PLAN', 'NO_PLAN')
),
islands AS (
    SELECT
        *,
        month - TO_MONTHS(CAST(ROW_NUMBER() OVER (
            PARTITION BY sku_id, channel_id, direction ORDER BY month
        ) AS INTEGER)) AS island
    FROM misses
)
SELECT
    sku_id,
    channel_id,
    CASE WHEN direction > 0 THEN 'Sold above plan' ELSE 'Sold below plan' END AS direction,
    MIN(month) AS first_month,
    COUNT(*) AS months_in_a_row,
    SUM(abs_error_units) AS error_units
FROM islands
GROUP BY sku_id, channel_id, direction, island
HAVING COUNT(*) >= 2
ORDER BY months_in_a_row DESC, error_units DESC;

-- name: latest_month_actions
-- What should the team act on now? The three largest misses per channel.
SELECT
    c.channel_name,
    s.sku_name,
    f.planned_units,
    f.actual_units,
    f.deviation_units,
    f.root_cause,
    CASE f.root_cause
        WHEN 'STOCK_OUT' THEN 'Supply: check reorder point and open orders'
        WHEN 'CHANNEL_SHIFT' THEN 'Planning: fix stock on the paired channel, do not raise this plan'
        WHEN 'LAUNCH_OVERPLANNED' THEN 'Category: reset the launch curve with real sales'
        WHEN 'DEMAND_ABOVE_PLAN' THEN 'Channel: confirm if the lift will last, then raise the plan'
        ELSE 'Channel: check price, listing and ads before cutting the plan'
    END AS next_step
FROM fact_plan_vs_actual AS f
INNER JOIN dim_channel AS c USING (channel_id)
INNER JOIN dim_sku AS s USING (sku_id)
WHERE f.month = (SELECT MAX(month) FROM fact_plan_vs_actual)
  AND f.root_cause NOT IN ('ON_PLAN', 'NO_PLAN')
QUALIFY ROW_NUMBER() OVER (PARTITION BY f.channel_id ORDER BY f.abs_error_units DESC, f.sku_id) <= 3
ORDER BY c.channel_name, f.abs_error_units DESC;
