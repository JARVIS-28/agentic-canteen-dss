"""Run the research-only chronological experiment suite."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .simulation.demand_generator import generate_demand
from .simulation.evaluation import chronological_forecasts, evaluate_policies, forecasting_metrics
from .simulation.scenarios import save_configuration, scenario_configs


def empirical_summary(values):
    values = np.asarray(values, dtype=float)
    return {
        "mean": float(np.mean(values)),
        "std": float(np.std(values, ddof=1)) if len(values) > 1 else 0.0,
        "empirical_p2_5": float(np.percentile(values, 2.5)),
        "empirical_p97_5": float(np.percentile(values, 97.5)),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-days", type=int, default=90)
    parser.add_argument("--horizon", type=int, default=150)
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--output", type=Path, default=Path("research/results"))
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    save_configuration(args.output / "experiment_configuration.json")

    forecast_rows = []
    policy_seed_rows = []
    scenario_rows = []
    ablation_rows = []
    paired_rows = []
    risk_ablation_rows = []
    forecasting_ablation_rows = []

    for scenario_name, base_config in scenario_configs().items():
        for seed in range(args.seeds):
            config = base_config
            frame = generate_demand(
                type(config)(
                    **{**config.__dict__, "seed": base_config.seed + seed}
                ),
                args.horizon,
            )
            test = frame.iloc[args.train_days:]
            forecasts = chronological_forecasts(frame, args.train_days)
            for row in forecasting_metrics(test["demand"].to_numpy(), forecasts).to_dict("records"):
                forecast_rows.append({"scenario": scenario_name, "seed": seed, **row})

            paired = forecasts
            per_seed_actual = test["demand"].to_numpy()
            baseline_differences = {}
            for baseline in ("fixed_50", "moving_average", "seasonal_naive"):
                context_mae = np.mean(np.abs(per_seed_actual - paired["context_adjusted"]))
                baseline_mae = np.mean(np.abs(per_seed_actual - paired[baseline]))
                difference = baseline_mae - context_mae
                baseline_differences[baseline] = float(difference)
            for baseline, difference in baseline_differences.items():
                paired_rows.append({
                    "scenario": scenario_name,
                    "seed": seed,
                    "comparison": f"context_vs_{baseline}",
                    "paired_mae_difference": difference,
                    "relative_mae_reduction": (
                        difference / np.mean(np.abs(
                            per_seed_actual - paired[baseline]
                        ))
                        if np.mean(np.abs(per_seed_actual - paired[baseline])) > 0 else None
                    ),
                })

            inventory = evaluate_policies(frame, args.train_days)
            for policy, metrics in inventory.items():
                policy_seed_rows.append({"scenario": scenario_name, "seed": seed, "policy": policy, **metrics})
                for key, value in metrics.items():
                    scenario_rows.append({"scenario": scenario_name, "policy": policy, "metric": key, "value": value})

            for ablation in ("without_calendar", "without_weather", "without_risk", "full"):
                inventory = evaluate_policies(
                    frame,
                    args.train_days,
                    ablation=ablation,
                    risk_guard=(ablation != "without_risk"),
                )
                for policy, metrics in inventory.items():
                    if policy == "context_adjusted":
                        ablation_rows.append({
                            "scenario": scenario_name,
                            "seed": seed,
                            "ablation": ablation,
                            **metrics,
                        })

            for ablation, key in (
                ("full", "context_full"),
                ("without_calendar", "context_no_calendar"),
                ("without_weather", "context_no_weather"),
            ):
                for row in forecasting_metrics(
                    test["demand"].to_numpy(),
                    {key: forecasts[key]},
                ).to_dict("records"):
                    forecasting_ablation_rows.append({
                        "scenario": scenario_name,
                        "seed": seed,
                        "ablation": ablation,
                        **row,
                    })

            stress_inventory_enabled = evaluate_policies(
                frame, args.train_days, cash_on_hand=100.0, risk_guard=True
            )
            stress_inventory_disabled = evaluate_policies(
                frame, args.train_days, cash_on_hand=100.0, risk_guard=False
            )
            for policy in stress_inventory_enabled:
                risk_ablation_rows.append({
                    "scenario": scenario_name,
                    "seed": seed,
                    "policy": policy,
                    "risk_guard": "enabled",
                    **stress_inventory_enabled[policy],
                })
                risk_ablation_rows.append({
                    "scenario": scenario_name,
                    "seed": seed,
                    "policy": policy,
                    "risk_guard": "disabled",
                    **stress_inventory_disabled[policy],
                })

    pd.DataFrame(forecast_rows).to_csv(args.output / "forecasting_comparison.csv", index=False)
    pd.DataFrame(policy_seed_rows).to_csv(args.output / "inventory_policy_comparison.csv", index=False)
    pd.DataFrame(scenario_rows).to_csv(args.output / "scenario_sensitivity.csv", index=False)
    pd.DataFrame(ablation_rows).to_csv(args.output / "ablation_results.csv", index=False)
    pd.DataFrame(paired_rows).to_csv(args.output / "paired_comparisons.csv", index=False)
    pd.DataFrame(risk_ablation_rows).to_csv(args.output / "risk_guard_ablation.csv", index=False)
    pd.DataFrame(forecasting_ablation_rows).to_csv(args.output / "forecasting_ablation.csv", index=False)

    paired_summary_rows = []
    paired_frame = pd.DataFrame(paired_rows)
    for (scenario, comparison), group in paired_frame.groupby(["scenario", "comparison"]):
        differences = group["paired_mae_difference"].dropna().to_numpy()
        relative = group["relative_mae_reduction"].dropna().to_numpy()
        context_method = comparison.replace("context_vs_", "")
        seed_rows = group.merge(
            pd.DataFrame(forecast_rows),
            on=["scenario", "seed"],
        )
        context_wins = 0
        baseline_wins = 0
        pivot = pd.DataFrame(forecast_rows).pivot_table(
            index=["scenario", "seed"],
            columns="method",
            values="mae",
        )
        subset = pivot.loc[scenario]
        context_wins = int((subset["context_adjusted"] < subset[context_method]).sum())
        baseline_wins = int((subset[context_method] < subset["context_adjusted"]).sum())
        paired_summary_rows.append({
            "scenario": scenario,
            "comparison": comparison,
            "mean_paired_mae_difference": float(np.mean(differences)),
            "mean_relative_mae_reduction": float(np.mean(relative)) if len(relative) else None,
            "median_paired_difference": float(np.median(differences)),
            "context_wins": context_wins,
            "baseline_wins": baseline_wins,
            "tied_wins": int(len(differences) - context_wins - baseline_wins),
            "empirical_p2_5": float(np.percentile(differences, 2.5)),
            "empirical_p97_5": float(np.percentile(differences, 97.5)),
        })
    pd.DataFrame(paired_summary_rows).to_csv(
        args.output / "paired_comparison_summary.csv", index=False
    )

    summary = {}
    for table_name, frame in (
        ("forecasting", pd.DataFrame(forecast_rows)),
        ("inventory", pd.DataFrame(policy_seed_rows)),
        ("ablation", pd.DataFrame(ablation_rows)),
    ):
        summary[table_name] = {}
        metric_columns = [c for c in frame.columns if c not in ("scenario", "seed", "method", "policy", "ablation")]
        group_columns = ["scenario"]
        if "method" in frame:
            group_columns.append("method")
        if "policy" in frame:
            group_columns.append("policy")
        if "ablation" in frame:
            group_columns.append("ablation")
        for keys, group in frame.groupby(group_columns):
            key_name = "_".join(str(k) for k in keys if k is not None)
            summary[table_name][key_name] = {
                metric: empirical_summary(group[metric].dropna().to_numpy())
                for metric in metric_columns
                if metric in group
            }

    (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Wrote reproducible research outputs to {args.output}")


if __name__ == "__main__":
    main()
