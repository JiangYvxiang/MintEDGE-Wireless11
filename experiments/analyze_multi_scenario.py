"""Summarise a completed multi-scenario MintEDGE experiment matrix.

The script reads every run CSV produced by ``run_multi_scenario.py`` and writes:
  * run_summary.csv: one row per seed/strategy run;
  * scenario_summary.csv: three-seed means and paired strategy deltas.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev


def number(row: dict[str, str], column: str) -> float:
    return float(row.get(column, 0) or 0)


def summarise_run(path: Path) -> dict[str, float | int | str]:
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"Empty results file: {path}")

    util_columns = [column for column in rows[0] if column.startswith("server_util_")]
    dynamic_wh = sum(number(row, "dynamic_W_servers") for row in rows) / 3600
    idle_wh = sum(number(row, "idle_W_servers") for row in rows) / 3600
    link_wh = sum(number(row, "W_links") for row in rows) / 3600
    requests = sum(number(row, "total_requests") for row in rows)
    rejected = sum(number(row, "total_rejected") for row in rows)
    loaded_servers = mean(
        sum(number(row, column) > 0 for column in util_columns) for row in rows
    )
    return {
        "rows": len(rows),
        "dynamic_energy_Wh": dynamic_wh,
        "idle_energy_Wh": idle_wh,
        "link_energy_Wh": link_wh,
        "total_energy_Wh": dynamic_wh + idle_wh + link_wh,
        "total_requests": requests,
        "total_rejected": rejected,
        "rejection_rate_pct": 100 * rejected / requests if requests else 0,
        "mean_loaded_servers": loaded_servers,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", type=Path, required=True)
    args = parser.parse_args()
    results_dir = args.results_dir
    manifest = json.loads((results_dir / "manifest.json").read_text())
    # The manifest stores one entry per run, so several entries share a scenario.
    scenario_config = {item["scenario"]: item for item in manifest["scenarios"]}

    run_rows: list[dict[str, float | int | str]] = []
    for file_path in sorted(results_dir.glob("*/*/*.csv")):
        scenario, strategy = file_path.parts[-3:-1]
        seed = int(file_path.stem.rsplit("seed", 1)[1])
        run_rows.append({
            "scenario": scenario,
            "city": scenario_config[scenario]["city"],
            "strategy": strategy,
            "seed": seed,
            **summarise_run(file_path),
        })

    run_fields = list(run_rows[0])
    with (results_dir / "run_summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=run_fields)
        writer.writeheader()
        writer.writerows(run_rows)

    grouped: dict[str, dict[str, list[dict[str, float | int | str]]]] = defaultdict(lambda: defaultdict(list))
    for row in run_rows:
        grouped[str(row["scenario"])][str(row["strategy"])].append(row)

    metrics = ["total_energy_Wh", "idle_energy_Wh", "dynamic_energy_Wh", "link_energy_Wh", "rejection_rate_pct", "mean_loaded_servers"]
    summary_rows: list[dict[str, float | str]] = []
    for scenario, strategies in sorted(grouped.items()):
        default = strategies["default"]
        energy = strategies["energy-consolidation"]
        row: dict[str, float | str] = {
            "scenario": scenario,
            "city": str(default[0]["city"]),
            "replications": len(default),
        }
        for metric in metrics:
            default_values = [float(item[metric]) for item in default]
            energy_values = [float(item[metric]) for item in energy]
            row[f"default_{metric}_mean"] = mean(default_values)
            row[f"energy_{metric}_mean"] = mean(energy_values)
            row[f"energy_minus_default_{metric}"] = mean(energy_values) - mean(default_values)
            if metric == "total_energy_Wh":
                row["energy_saving_pct"] = 100 * (mean(default_values) - mean(energy_values)) / mean(default_values)
                row["total_energy_Wh_default_sd"] = stdev(default_values)
                row["total_energy_Wh_energy_sd"] = stdev(energy_values)
        summary_rows.append(row)

    summary_fields = list(summary_rows[0])
    with (results_dir / "scenario_summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"Wrote {len(run_rows)} run summaries and {len(summary_rows)} scenario summaries to {results_dir}")


if __name__ == "__main__":
    main()
