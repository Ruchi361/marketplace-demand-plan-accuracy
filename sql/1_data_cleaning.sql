-- Load the files
CREATE OR REPLACE TABLE products  AS SELECT * FROM read_csv('../dataset/products.csv');
CREATE OR REPLACE TABLE channels  AS SELECT * FROM read_csv('../dataset/channels.csv');
CREATE OR REPLACE TABLE plan      AS SELECT * FROM read_csv('../dataset/plan.csv');
CREATE OR REPLACE TABLE sales_raw AS SELECT * FROM read_csv('../dataset/sales.csv');

-- Problems in the raw sales file:
--   1. some SKU codes have spaces or are in lower case
--   2. some days were loaded twice, the later load is the corrected one
--   3. SKU999 does not exist in the product list
CREATE OR REPLACE TABLE sales AS
SELECT
    date,
    UPPER(TRIM(sku_id)) AS sku_id,
    channel_id,
    units_sold,
    in_stock
FROM sales_raw
WHERE UPPER(TRIM(sku_id)) IN (SELECT sku_id FROM products)
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY date, UPPER(TRIM(sku_id)), channel_id
    ORDER BY loaded_at DESC
) = 1;
