"""Run reproducible MintEDGE strategy comparisons across scenarios.

Examples:
  python experiments/run_multi_scenario.py --simulation-time 300
  python experiments/run_multi_scenario.py --scenarios maastricht-default-central
"""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import mintedge
import settings


CITIES = {
    "maastricht": (50.8695, 50.8303, 5.7417, 5.6415),
    "eindhoven": (51.4750, 51.4050, 5.5050, 5.4050),
    "rotterdam": (51.9550, 51.8600, 4.5700, 4.3900),
}

# city, cars, people, stationary users, fraction of BSs hosting servers,
# server-location policy.  The first three entries test geography; low/high
# test input load; random tests a different set of base stations.
SCENARIOS = {
    "maastricht-default-central": ("maastricht", 2500, 500, 100, 0.50, "central"),
    "eindhoven-default-central": ("eindhoven", 2500, 500, 100, 0.50, "central"),
    "rotterdam-default-central": ("rotterdam", 2500, 500, 100, 0.50, "central"),
    "maastricht-low-central": ("maastricht", 1000, 200, 40, 0.50, "central"),
    "maastricht-high-central": ("maastricht", 5000, 1000, 200, 0.50, "central"),
    "maastricht-default-random": ("maastricht", 2500, 500, 100, 0.50, "random"),
}


def configure_scenario(name: str, seed: int) -> dict:
    city, cars, people, stationary, server_share, placement = SCENARIOS[name]
    north, south, east, west = CITIES[city]
    settings.NORTH, settings.SOUTH = north, south
    settings.EAST, settings.WEST = east, west
    settings.NUMBER_OF_CARS = cars
    settings.NUMBER_OF_PEOPLE = people
    settings.NUMBER_OF_STATIONARY = stationary
    settings.SHARE_OF_SERVERS = server_share
    settings.SERVER_PLACEMENT = placement
    # Both strategies see the same deployment for the same experiment seed.
    settings.SERVER_PLACEMENT_SEED = 10_000 + seed
    return {
        "scenario": name,
        "city": city,
        "bounds": {"north": north, "south": south, "east": east, "west": west},
        "cars": cars,
        "people": people,
        "stationary": stationary,
        "server_share": server_share,
        "server_placement": placement,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Compare MintEDGE strategies across city, load, and deployment scenarios."
    )
    parser.add_argument("--simulation-time", type=int, default=300)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    parser.add_argument("--output-dir", default="experiments/results/multi_scenario")
    parser.add_argument("--scenarios", nargs="+", choices=sorted(SCENARIOS), default=sorted(SCENARIOS))
    parser.add_argument(
        "--strategies",
        nargs="+",
        choices=["default", "energy-consolidation"],
        default=["default", "energy-consolidation"],
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "simulation_time_seconds": args.simulation_time,
        "seeds": args.seeds,
        "strategies": args.strategies,
        "scenarios": [],
    }

    for scenario_name in args.scenarios:
        for seed in args.seeds:
            metadata = configure_scenario(scenario_name, seed)
            for strategy in args.strategies:
                output_path = output_dir / scenario_name / strategy / f"{strategy}_seed{seed}.csv"
                output_path.parent.mkdir(parents=True, exist_ok=True)
                if output_path.exists():
                    raise FileExistsError(
                        f"Refusing to append to an existing result: {output_path}"
                    )
                print(f"Running {scenario_name} | {strategy} | seed={seed}")
                simulation = mintedge.Simulation(args.simulation_time, str(output_path), seed)
                simulation.run(strategy)
                manifest["scenarios"].append({**metadata, "strategy": strategy, "seed": seed, "output": str(output_path)})

    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
