-- One row per month, SKU and channel: what we planned, what we sold, and why it missed.
-- The plan used is the one issued the month before, because stock was bought against it.
CREATE OR REPLACE TABLE plan_vs_sales AS
WITH monthly_sales AS (
    SELECT
        DATE_TRUNC('month', date)::DATE AS month,
        sku_id,
        channel_id,
        SUM(units_sold) AS sold,
        SUM(CASE WHEN in_stock = 0 THEN 1 ELSE 0 END) AS oos_days,
        AVG(CASE WHEN in_stock = 1 THEN units_sold END) AS avg_daily_sale
    FROM sales
    WHERE date >= '2025-01-01'
    GROUP BY 1, 2, 3
),
last_plan AS (
    SELECT target_month, sku_id, channel_id, planned_units
    FROM plan
    WHERE DATE_DIFF('month', plan_issue_date, target_month) = 1
),
joined AS (
    SELECT
        s.month, s.sku_id, p.sku_name, p.unit_price, s.channel_id, c.channel_name, c.channel_group,
        DATE_DIFF('month', p.launch_date, s.month) < 3 AS new_launch,
        l.planned_units AS planned,
        s.sold,
        s.oos_days,
        -- sales missed on out-of-stock days, using the average of in-stock days
        ROUND(s.oos_days * s.avg_daily_sale) AS lost_units
    FROM monthly_sales s
    JOIN products p ON p.sku_id = s.sku_id
    JOIN channels c ON c.channel_id = s.channel_id
    LEFT JOIN last_plan l                      -- left join so a missing plan is not hidden
        ON l.target_month = s.month AND l.sku_id = s.sku_id AND l.channel_id = s.channel_id
),
with_gap AS (
    SELECT
        *,
        sold - planned AS gap,
        ABS(sold - planned) AS error,
        -- units lost by the other seller on the same marketplace
        SUM(lost_units) OVER (PARTITION BY month, sku_id, channel_group) - lost_units AS lost_by_other_seller
    FROM joined
)
SELECT
    *,
    CASE
        WHEN planned IS NULL THEN 'No plan'
        WHEN error < 30 OR error < 0.2 * planned THEN 'On plan'
        WHEN gap < 0 AND lost_units >= 0.5 * error THEN 'Out of stock'
        WHEN gap > 0 AND lost_by_other_seller >= 0.5 * error THEN 'Shifted from other seller'
        WHEN gap < 0 AND new_launch THEN 'New launch planned too high'
        WHEN gap > 0 THEN 'Demand higher than plan'
        ELSE 'Demand lower than plan'
    END AS reason
FROM with_gap;
