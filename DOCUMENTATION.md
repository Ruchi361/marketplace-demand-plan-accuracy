# Documentation

## Business problem

The brand buys stock based on a monthly demand plan. When sales are different from the plan, there is either extra stock or lost sales. The team needs to know the reason, because a wrong plan and a stock-out need different action.

## Data

**sales.csv** - one row per day, SKU and channel

| Column | Meaning |
|---|---|
| date | Sales date |
| sku_id, channel_id | Product and channel |
| units_sold | Units sold. 60 rows are empty |
| in_stock | 1 if available, 0 if not |
| loaded_at | When the row was loaded. The latest one is correct |

**plan.csv**

| Column | Meaning |
|---|---|
| plan_issue_date | Day the plan was made, the 20th of a month |
| target_month | Month being planned |
| sku_id, channel_id | Product and channel |
| planned_units | Planned units |

Each month is planned three times: 3, 2 and 1 month before.

**products.csv:** sku_id, sku_name, category, unit_price, launch_date

**channels.csv:** channel_id, channel_name, channel_group

## Calculations

- Gap = sold - planned
- Error % = total of all gaps without the minus sign ÷ total sold. This is also called WAPE
- Lost units = out of stock days × average sale on in-stock days
- Demand = sold + lost units

## Choices

- **Which plan:** the one made a month before, because stock was bought using it
- **Why WAPE and not average % error:** a SKU with a plan of 5 and sale of 10 is 100% wrong, but it is only 5 units
- **Order of reasons:** stock-out is checked first. If there was no stock, low sales do not tell us anything about demand
- **Limits of 20% and 30 units:** my assumption, so that small gaps are not counted as misses

## Checks

- Total units are the same in the daily table and the monthly table
- SKUs without a plan are kept and shown as "No plan"
