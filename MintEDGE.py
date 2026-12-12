import argparse
import sys
import time
from pathlib import Path
import mintedge

if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--strategy",
        choices=["default", "greedy-dst", "energy-consolidation"],
        default="default",
    )
    parser.add_argument(
        "--running-times", required = True, help = "run the test multiple times with different random numbers"
    )
    parser.add_argument(
        "--simulation-time", required=True, help="time to be simulated"
    )
    parser.add_argument(
        "--seed", required=True, help="starting seed for the random generator, +1 each time run"
    )
    parser.add_argument("--output", required=True, help="output file path")

    args = sys.argv[1:]
    args = parser.parse_args(args)

    strategy = args.strategy
    sim_time = int(args.simulation_time)
    running_times = int(args.running_times)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    seed = int(args.seed)

    # Record the start time
    for i in range(running_times):
        start_time = time.time()
        current_seed = seed + i 
        output = output_dir / f"{strategy}_seed{current_seed}.csv"
        sim = mintedge.Simulation(sim_time, str(output), current_seed)
        sim.run(strategy)

        # Record the end time
        end_time = time.time()

        # Calculate the execution time
        execution_time = end_time - start_time
        print(f"Execution Time: {execution_time:.2f} seconds")
