# Demand Plan vs Sales Analysis

Every month a brand plans how many units of each SKU it will sell on each online channel, and buys stock based on that plan. In this project I compare the plan with actual sales for 2025 and find out why they are different.

**Tools used:** SQL (DuckDB), Python (Pandas, Matplotlib), Excel

![Excel dashboard](images/dashboard.png)

## Business questions

1. How far are sales from the plan each month?
2. Which channel has the highest error?
3. What are the main reasons for missing the plan?
4. Is the plan too high, or are we short of stock?
5. Which SKUs lost the most sales value because of stock-outs?
6. Which SKUs keep missing the plan month after month?

## Dataset

I created this dataset with a Python script, because real demand plans are confidential. The brand, products and numbers are not real.

- `sales.csv` - daily units sold and stock status, 51,870 rows
- `plan.csv` - monthly demand plan, 3,429 rows
- `products.csv` - 20 products with price and launch date
- `channels.csv` - 5 channels

## Folder structure

```
├── dataset/      CSV files and the script that creates them
├── sql/          cleaning, plan vs sales table, business questions
├── notebook/     full analysis with output and charts
├── dashboard/    Excel dashboard with a channel filter
└── images/
```

## Step 1: Data cleaning

[`sql/1_data_cleaning.sql`](sql/1_data_cleaning.sql)

- Some SKU codes had extra spaces or lower case letters (300 rows)
- Some days were loaded twice. I kept the latest load, because it has the corrected number (140 rows removed)
- `SKU999` is not in the product list, so I removed it (25 rows)

```sql
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY date, UPPER(TRIM(sku_id)), channel_id
    ORDER BY loaded_at DESC
) = 1
```

## Step 2: Compare plan and sales

[`sql/2_plan_vs_sales.sql`](sql/2_plan_vs_sales.sql)

This makes one table with one row per month, SKU and channel. Each row also gets a reason:

- **Out of stock** - lost units explain at least half of the gap
- **Shifted from other seller** - the other seller on the same marketplace was out of stock, so its customers came here
- **New launch planned too high** - first 3 months after launch
- **Demand higher / lower than plan** - none of the above
- **On plan** - the gap is under 20% or under 30 units

Lost units = out of stock days × average daily sale on the days when stock was available.

## Step 3: Results

[`notebook/demand_plan_analysis.ipynb`](notebook/demand_plan_analysis.ipynb)

**The total looks fine, but the detail does not.** Total plan and total sales are close every month. At SKU and channel level the error is 20.3%.

![Planned vs sold](images/plan_vs_sold.png)

**Stock-outs are the biggest reason for missing the plan**, about 33,000 units.

![Reasons](images/reasons.png)

**The plan is not really too high.**

| Plan compared with | Difference |
|---|---|
| Units sold | +5.8% |
| Units sold + units lost to stock-outs | +0.8% |

**Lemon Iced Tea lost the most sales value** from stock-outs, followed by Baked Chips and Sesame Oil.

![Lost sales](images/lost_sales.png)

**Marketplace A should be planned as one.** It has two sellers, and customers move between them. The error is 22.3% when they are planned separately and 14.0% when planned together.

**A simple average is not better than the plan.** I tested a 60-day average. Its error was 18.8%, and the plan's was 14.8%.

## What I would suggest

- Fix stock for the top 5 SKUs in the lost sales chart before reducing any plan
- Plan both Marketplace A sellers together, then split the quantity
- Check the error at SKU and channel level every month, not only the total

Columns, formulas and choices are explained in [DOCUMENTATION.md](DOCUMENTATION.md).

## Limitations

- The dataset is made up, so the reasons are cleaner than they would be in real data
- Lost units are an estimate
- Offers, price changes and ads are not included

## How to run

```
pip install -r requirements.txt
cd notebook
jupyter notebook demand_plan_analysis.ipynb
```

## Contact

Ruchi Pandey - [LinkedIn](https://www.linkedin.com/in/ruchi-pandey-3800282a6/)
