# Business logic

## Which plan is used

Each month is planned three times: three, two and one months ahead. Accuracy uses the plan issued **one month ahead**. Using a later revision would make the plan look better than the one the team bought stock against.

## Measures

| Measure | Formula | How to read it |
|---|---|---|
| WAPE | sum of absolute error ÷ sum of units sold | Size of the error. Lower is better. |
| Bias | (planned − sold) ÷ sold | Above zero means plans are too high |
| Estimated lost units | out-of-stock days × average sales on in-stock days that month | Sales missed because there was no stock |
| Estimated demand | units sold + estimated lost units | What would have sold with full stock |

WAPE is used instead of an average of percentages (MAPE) because small products with tiny plans would otherwise dominate the result.

## Root cause rules

The first rule that matches wins.

| Order | Cause | Rule |
|---|---|---|
| 1 | No plan | No plan was issued one month ahead |
| 2 | On plan | Error is under 30 units or under 20% of the plan |
| 3 | Stock-out | Sold below plan, and lost units explain at least half the gap |
| 4 | Channel shift | Sold above plan, and units lost by the other channel on the same site explain at least half the gap |
| 5 | Launch overplanned | Sold below plan in the first three months after launch |
| 6 | Demand above plan | Any other month sold above plan |
| 7 | Demand below plan | Any other month sold below plan |

Stock-out comes before the demand rules because low sales with no stock say nothing about demand. The 20%, 30-unit and half-the-gap limits are assumptions for this project. In a real team they should be agreed with planners.

## Edge cases

| Case | Treatment |
|---|---|
| Sales missing for a day | Left out of totals and averages, and counted in `cleaning_log.csv` |
| Two loads for the same day | The later load is kept |
| Code not in the product list | Removed and counted |
| Product launched during the year | Included from its launch month |
| No plan | Left out of WAPE and bias, and reported separately |
