-- Clean daily sales: one trusted row per day, SKU and channel.
CREATE TABLE stg_daily_sales AS
WITH standardised AS (
    SELECT
        date,
        UPPER(TRIM(sku_id)) AS sku_id,
        channel_id,
        units_sold,
        in_stock,
        loaded_at
    FROM raw_daily_sales
),
latest AS (
    -- A later load replaces an earlier one. Exact copies collapse to one row.
    SELECT *
    FROM standardised
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY date, sku_id, channel_id
        ORDER BY loaded_at DESC
    ) = 1
)
SELECT
    l.date,
    l.sku_id,
    l.channel_id,
    l.units_sold,                          -- stays NULL when the export had no value
    l.in_stock = 1 AS is_in_stock
FROM latest AS l
INNER JOIN dim_sku AS s USING (sku_id);    -- drops codes missing from the SKU master

-- What cleaning changed, so nothing disappears silently.
CREATE TABLE cleaning_log AS
WITH coded AS (
    SELECT *, UPPER(TRIM(sku_id)) AS clean_sku FROM raw_daily_sales
)
SELECT 'raw rows' AS step, COUNT(*) AS row_count FROM coded
UNION ALL
SELECT 'SKU codes reformatted', COUNT(*) FROM coded WHERE sku_id <> clean_sku
UNION ALL
SELECT 'rows with unknown SKU removed', COUNT(*) FROM coded
WHERE clean_sku NOT IN (SELECT sku_id FROM dim_sku)
UNION ALL
SELECT 'repeated or corrected rows removed',
       (SELECT COUNT(*) FROM coded WHERE clean_sku IN (SELECT sku_id FROM dim_sku))
     - (SELECT COUNT(*) FROM stg_daily_sales)
UNION ALL
SELECT 'clean rows', COUNT(*) FROM stg_daily_sales
UNION ALL
SELECT 'clean rows with units missing', COUNT(*) FROM stg_daily_sales WHERE units_sold IS NULL;
