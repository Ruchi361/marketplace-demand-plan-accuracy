-- Tables with keys and constraints. Raw sales have no primary key on purpose:
-- the export contains repeated rows, which 02_staging.sql resolves.
CREATE TABLE dim_sku (
    sku_id       VARCHAR PRIMARY KEY,
    sku_name     VARCHAR NOT NULL,
    category     VARCHAR NOT NULL,
    unit_price   INTEGER NOT NULL CHECK (unit_price > 0),
    launch_date  DATE    NOT NULL
);

CREATE TABLE dim_channel (
    channel_id     VARCHAR PRIMARY KEY,
    channel_name   VARCHAR NOT NULL,
    channel_group  VARCHAR NOT NULL   -- channels in one group sell on the same site
);

-- One row per plan version. Each target month is planned 3, 2 and 1 months ahead.
CREATE TABLE demand_plan (
    plan_issue_date  DATE    NOT NULL,
    target_month     DATE    NOT NULL,
    sku_id           VARCHAR NOT NULL REFERENCES dim_sku (sku_id),
    channel_id       VARCHAR NOT NULL REFERENCES dim_channel (channel_id),
    planned_units    INTEGER NOT NULL CHECK (planned_units >= 0),
    PRIMARY KEY (plan_issue_date, target_month, sku_id, channel_id)
);

CREATE TABLE raw_daily_sales (
    date        DATE,
    sku_id      VARCHAR,
    channel_id  VARCHAR,
    units_sold  INTEGER,
    in_stock    INTEGER,
    loaded_at   DATE
);
