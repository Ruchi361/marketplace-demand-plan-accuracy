-- Error % = total difference between plan and sales / total sales (also called WAPE)

-- Q1. How far are sales from the plan each month?
SELECT
    month,
    SUM(planned) AS planned,
    SUM(sold) AS sold,
    ROUND(100.0 * SUM(error) / SUM(sold), 1) AS error_pct,
    ROUND(100.0 * SUM(error) / SUM(sold)
        - LAG(100.0 * SUM(error) / SUM(sold)) OVER (ORDER BY month), 1) AS change_vs_last_month
FROM plan_vs_sales
WHERE planned IS NOT NULL
GROUP BY month
ORDER BY month;

-- Q2. Which channel has the highest error?
SELECT
    channel_name,
    ROUND(100.0 * SUM(error) / SUM(sold), 1) AS error_pct,
    ROUND(100.0 * SUM(planned - sold) / SUM(sold), 1) AS plan_above_sales_pct
FROM plan_vs_sales
WHERE planned IS NOT NULL
GROUP BY channel_name
ORDER BY error_pct DESC;

-- Q3. What are the main reasons for missing the plan?
SELECT
    reason,
    COUNT(*) AS cases,
    SUM(error) AS error_units,
    ROUND(100.0 * SUM(error) / SUM(SUM(error)) OVER (), 1) AS share_pct
FROM plan_vs_sales
WHERE planned IS NOT NULL
GROUP BY reason
ORDER BY error_units DESC;

-- Q4. Is the plan too high, or are we short of stock?
SELECT
    ROUND(100.0 * (SUM(planned) / SUM(sold) - 1), 1) AS plan_vs_sales_pct,
    ROUND(100.0 * (SUM(planned) / SUM(sold + lost_units) - 1), 1) AS plan_vs_demand_pct
FROM plan_vs_sales
WHERE planned IS NOT NULL;

-- Q5. Which SKUs lost the most sales value because of stock-outs?
SELECT
    sku_name,
    SUM(oos_days) AS oos_days,
    SUM(lost_units) AS lost_units,
    SUM(lost_units * unit_price) AS lost_value,
    RANK() OVER (ORDER BY SUM(lost_units * unit_price) DESC) AS rnk
FROM plan_vs_sales
GROUP BY sku_name
ORDER BY rnk
LIMIT 10;

-- Q6. Which SKU and channel missed the plan in the same direction 3 or more months in a row?
WITH misses AS (
    SELECT sku_name, channel_name, month, error, SIGN(gap) AS direction
    FROM plan_vs_sales
    WHERE reason NOT IN ('On plan', 'No plan')
),
grouped AS (
    -- consecutive months end up with the same grp value
    SELECT *, DATE_DIFF('month', DATE '2025-01-01', month)
        - ROW_NUMBER() OVER (PARTITION BY sku_name, channel_name, direction ORDER BY month) AS grp
    FROM misses
)
SELECT
    sku_name,
    channel_name,
    CASE WHEN direction > 0 THEN 'above plan' ELSE 'below plan' END AS sold,
    MIN(month) AS from_month,
    COUNT(*) AS months_in_a_row,
    SUM(error) AS error_units
FROM grouped
GROUP BY sku_name, channel_name, direction, grp
HAVING COUNT(*) >= 3
ORDER BY months_in_a_row DESC, error_units DESC;
