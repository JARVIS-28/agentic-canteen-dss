# Canteen IQ Reproducible Research Benchmark

## Environment

- Python 3.10+ (the repository was validated with Python 3.12)
- NumPy, pandas, and scikit-learn
- No external API or paid service is required

From the repository root:

```powershell
python -m research.run_experiments --seeds 100 --train-days 90 --horizon 150 --output research/results
python -m pytest research/tests -q
```

## Separation and assumptions

The demand generator is independent of procurement policies. Each scenario stores
its seed and parameters in `research/results/experiment_configuration.json`.
The demand generator creates calendar, weather, and disturbance features; the
policies receive only past observations and current context. The Ridge context
model is fitted only on the first 90 days. Test observations are not used for
fitting or parameter selection.

The inventory model has no shelf life, supplier lead time, or capacity limits.
Stock carries into the next day for the purposes of simulation; thus surplus is
not food waste and shortage is not an observed canteen stockout.

## Forecast baselines

- Fixed 50 quantity
- Seven-observation moving average
- Previous-week seasonal naive
- Ridge context model fitted only on historical observations

Forecasting is evaluated before procurement quantities. MAE is mean absolute
error, RMSE is the square root of mean squared error, WAPE is
`sum(abs(actual-predicted))/sum(abs(actual))`, and mean bias is
`mean(predicted-actual)`.
WAPE is `null` in structured outputs when total actual demand is zero;
it is never converted to 0.0. CSV aggregation excludes such undefined
values and the raw run remains available for auditing.

## Policies and metrics

The context-adjusted policy converts a fitted demand prediction into an order.
The 80% cash limit is the optional risk guard. Inventory outputs include
simulated surplus, shortage, mean daily values, service level
`fulfilled demand / total demand`, expenditure, liquidity violations, and
recommendation stability. No real-world waste or stockout reduction is claimed.

## Reproducibility

Use one seed base per run. Seed `2026 + run index` is used for each scenario.
Reports include 100 run means, sample standard deviations, and empirical 2.5th
and 97.5th percentiles. These percentiles describe the empirical distribution
of seeds and are not population confidence intervals.
