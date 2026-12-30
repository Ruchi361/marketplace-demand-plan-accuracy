-- Each check returns the number of failing rows. Zero means the check passed.
SELECT 'duplicate day, SKU and channel in clean sales' AS check_name, COUNT(*) AS failures
FROM (
    SELECT 1 FROM stg_daily_sales GROUP BY date, sku_id, channel_id HAVING COUNT(*) > 1
)
UNION ALL
SELECT 'duplicate month, SKU and channel in fact table', COUNT(*)
FROM (
    SELECT 1 FROM fact_plan_vs_actual GROUP BY month, sku_id, channel_id HAVING COUNT(*) > 1
)
UNION ALL
SELECT 'sales with an unknown channel', COUNT(*)
FROM stg_daily_sales AS s
LEFT JOIN dim_channel AS c USING (channel_id)
WHERE c.channel_id IS NULL
UNION ALL
SELECT 'negative units', COUNT(*) FROM stg_daily_sales WHERE units_sold < 0
UNION ALL
SELECT 'sales recorded while out of stock', COUNT(*)
FROM stg_daily_sales WHERE NOT is_in_stock AND units_sold > 0
UNION ALL
SELECT 'missing days between launch and year end', COUNT(*)
FROM (
    SELECT s.sku_id, s.channel_id
    FROM stg_daily_sales AS s
    GROUP BY 1, 2
    HAVING COUNT(*) <> DATE_DIFF('day', MIN(date), DATE '2025-12-31') + 1
)
UNION ALL
SELECT 'more than 0.5% of clean rows missing units',
       CASE WHEN AVG(CASE WHEN units_sold IS NULL THEN 1.0 ELSE 0 END) > 0.005 THEN 1 ELSE 0 END
FROM stg_daily_sales
UNION ALL
SELECT 'fact units do not match clean sales units',
       CASE WHEN (SELECT SUM(actual_units) FROM fact_plan_vs_actual)
               = (SELECT SUM(units_sold) FROM stg_daily_sales WHERE date >= DATE '2025-01-01')
            THEN 0 ELSE 1 END
UNION ALL
SELECT 'fact rows without a root cause', COUNT(*) FROM fact_plan_vs_actual WHERE root_cause IS NULL;
