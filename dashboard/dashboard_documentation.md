# Dashboard design

The image is a mock-up drawn with Matplotlib from the pipeline results. A Power BI or Looker Studio version has not been built yet. This page is the specification for it.

![Dashboard mock-up](images/dashboard_mockup.png)

## Who uses it

| User | Question | Page |
|---|---|---|
| Head of marketplace | Are plans getting better, and what is it costing? | Overview |
| Demand planner | Which products and channels should I fix first? | Root cause |
| Supply team | Where are we losing sales to stock-outs? | Stock impact |

## Pages

1. **Overview:** WAPE, bias, lost units, missing plans, monthly trend and error by channel
2. **Root cause:** share of error by cause, then product and channel detail
3. **Stock impact:** out-of-stock days, lost units and lost sales value by product

**Filters:** month, channel group, channel, category, root cause.
**Drill-down:** company, then channel, then category, then product, then month.

## Power BI measures

These are written for the `fact_plan_vs_actual` table and have not been run in Power BI yet.

```dax
Units Sold = SUM ( fact_plan_vs_actual[actual_units] )

Units Sold With Plan =
CALCULATE ( [Units Sold], NOT ISBLANK ( fact_plan_vs_actual[planned_units] ) )

Plan Error % =
DIVIDE ( SUM ( fact_plan_vs_actual[abs_error_units] ), [Units Sold With Plan] )

Bias % =
DIVIDE ( SUM ( fact_plan_vs_actual[planned_units] ) - [Units Sold With Plan], [Units Sold With Plan] )

Lost Units = SUM ( fact_plan_vs_actual[est_lost_units] )

Lost Sales Value =
SUMX ( fact_plan_vs_actual, fact_plan_vs_actual[est_lost_units] * fact_plan_vs_actual[unit_price] )
```

`Plan Error %` always uses product and channel error, even on the company total. This stops misses in opposite directions from cancelling out.
