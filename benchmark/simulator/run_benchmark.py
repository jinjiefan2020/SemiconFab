#!/usr/bin/env python3
"""Run the MIMAC-2026 T1 dispatching baselines and SPEC §6 validation."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from copy import deepcopy
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, stdev
import sys

import numpy as np
import simpy

from mimac2026.metrics import compute_confidence_interval
from mimac2026.model import FabConfig
from mimac2026.sim import FabSimulator

BASELINES = ("fifo", "spt", "edd", "cr")
RUNS = ("fifo", "edd", "cr", "fifo_105")
RESULT_FIELDS = ("cycle_time", "tardiness", "utilization", "throughput", "wip")


def run_case(config, scenario, seed, warmup_days, run_days):
    if scenario == "fifo_105":
        config = deepcopy(config)
        config.arrival_rate_lots_h *= 1.05
    sim = FabSimulator(
        config, dispatcher="fifo" if scenario == "fifo_105" else scenario,
        seed=seed, warmup_days=warmup_days, run_length_days=run_days,
    )
    result = sim.run()
    # Stock inherited from warm-up still affects utilization and WIP, but lots
    # released before the evaluation window do not enter measured lot KPIs.
    completed = [lot for lot in sim.completed_lots if lot.arrival_time >= sim.warmup_h]
    if completed:
        cycle_time = mean((lot.completion_time - lot.arrival_time) / 24 for lot in completed)
        tardiness = mean(max(0, lot.completion_time - lot.due_date) / 24 for lot in completed)
    else:
        cycle_time = tardiness = 0.0
    window = min(len(sim.wip_samples) // 2, 30 * 24)
    early = sim.wip_samples[:window]
    late = sim.wip_samples[-window:] if window else []
    return {
        "scenario": scenario,
        "seed": seed,
        "cycle_time": cycle_time,
        "tardiness": tardiness,
        "utilization": 100 * result.bottleneck_utilization,
        "throughput": len(completed) * config.lot_size_wafers / run_days,
        "wip": result.mean_wip,
        "completed": len(completed),
        "longest_stall": result.longest_wip_stall_h,
        "peak_queues": result.max_queue_lengths,
        "group_utilizations": result.tool_utilizations,
        "early_wip": mean(wip for _, wip in early) if early else None,
        "late_wip": mean(wip for _, wip in late) if late else None,
    }


def paired_t_test(differences):
    """Two-sided paired Student t-test on within-seed tardiness differences."""
    n = len(differences)
    average = mean(differences)
    spread = stdev(differences)
    if spread == 0:
        # Avoid asserting significance for a degenerate sample.
        return None, None
    t = float(average / (spread / math.sqrt(n)))
    df = n - 1
    # Substitute x = sqrt(df) tan(theta) in the Student t tail. Integrating
    # cos(theta) ** (df - 1) avoids subtracting nearly equal CDF values.
    start = math.atan(abs(t) / math.sqrt(df))
    width = (math.pi / 2 - start) / 1024
    samples = [math.cos(start + i * width) ** (df - 1) for i in range(1025)]
    area = (samples[0] + samples[-1] + 4 * sum(samples[1:-1:2]) + 2 * sum(samples[2:-1:2])) * width / 3
    normalizer = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(math.pi)
    return t, min(1.0, 2 * normalizer * area)


def summarize(runs, formal):
    fifo = runs["fifo"]
    utilization = mean(run["utilization"] for run in fifo)
    baseline_wip = mean(run["wip"] for run in fifo)
    growth = (mean(run["wip"] for run in runs["fifo_105"]) / baseline_wip - 1) * 100 if baseline_wip else None
    differences = np.subtract([run["tardiness"] for run in fifo], [run["tardiness"] for run in runs["cr"]])
    difference = float(differences.mean())
    t, pvalue = paired_t_test(differences.tolist()) if formal else (None, None)

    def status(passed):
        return ("PASS" if passed else "FAIL") if formal else "PRELIMINARY"

    all_runs = [run for scenario in RUNS for run in runs[scenario]]
    longest_stall = max(run["longest_stall"] for run in all_runs)
    peak_queues = {group: max(run["peak_queues"][group] for run in all_runs) for group in fifo[0]["peak_queues"]}
    windows = {
        scenario: {
            label: mean(run[key] for run in runs[scenario])
            for label, key in (("first_30_days", "early_wip"), ("last_30_days", "late_wip"))
            if runs[scenario][0][key] is not None
        }
        for scenario in RUNS
    }
    return [
        {"id": 1, "status": status(88 <= utilization <= 93), "lithography_pct": utilization},
        {"id": 2, "status": status(growth >= 35) if growth is not None else "NOT EVALUATED", "wip_growth_pct": growth},
        {"id": 3, "status": status(difference > 0 and pvalue is not None and pvalue < 0.01), "tardiness_difference_days": difference, "t_statistic": t, "pvalue": pvalue},
        {
            "id": 4,
            "status": ("FAIL" if any(run["completed"] == 0 for run in all_runs) else "REVIEW REQUIRED") if formal else "PRELIMINARY",
            "longest_in_process_stall_h": longest_stall,
            "peak_queues": peak_queues,
            "wip_windows": windows,
        },
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).parent
    parser.add_argument("--config", type=Path, default=root / "fab_config.json")
    parser.add_argument("--output-dir", type=Path, default=root / "results")
    parser.add_argument("--replications", type=int, default=5)
    parser.add_argument("--warmup-days", type=float, default=20)
    parser.add_argument("--run-days", type=float, default=60)
    parser.add_argument("--replication-data", type=Path, help="Recompute the report from matching raw replications")
    parser.add_argument("--jobs", type=int, default=1, help="Number of parallel replications")
    args = parser.parse_args()
    if args.replications < 1 or args.jobs < 1 or args.warmup_days < 0 or args.run_days <= 0:
        parser.error("Supply positive replications, jobs, and evaluation days, and nonnegative warm-up days.")

    config = FabConfig.from_file(args.config)
    seeds = list(range(100, 100 + args.replications))
    formal = args.warmup_days == 60 and args.run_days == 365 and args.replications == 30
    protocol = {
        "formal_t1": formal,
        "warmup_days": args.warmup_days,
        "run_days": args.run_days,
        "seeds": seeds,
        "arrival_rate": config.arrival_rate_lots_h,
        "pm_enabled": False,
        "lot_cohort": "released and completed within the evaluation window",
        "config_sha256": hashlib.sha256(args.config.read_bytes()).hexdigest(),
        "engine_sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((root / "mimac2026").glob("*.py"))
        },
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "simpy": simpy.__version__,
    }
    expected_runs = {(scenario, seed) for seed in seeds for scenario in RUNS}
    if args.replication_data:
        source = json.loads(args.replication_data.read_text())
        if source["protocol"] != protocol:
            parser.error("The raw replication protocol or engine does not match this invocation.")
        raw = source["replications"]
        if len(raw) != len(expected_runs) or {(row["scenario"], row["seed"]) for row in raw} != expected_runs:
            parser.error("The raw data is missing replications or contains duplicates.")
    else:
        print(f"{args.replications} seeds · {args.warmup_days:g}d warm-up + {args.run_days:g}d evaluation · {args.jobs} worker(s)", flush=True)
        # Interleave policies so progress shows coverage across the whole protocol.
        jobs = [(config, scenario, seed, args.warmup_days, args.run_days) for seed in seeds for scenario in RUNS]
        raw = []
        with ProcessPoolExecutor(max_workers=args.jobs) as executor:
            pending = [executor.submit(run_case, *job) for job in jobs]
            for future in as_completed(pending):
                row = future.result()
                raw.append(row)
                print(f"{len(raw):3}/{len(jobs)}  {row['scenario']:8} seed {row['seed']}  lithography {row['utilization']:.2f}%", flush=True)

    raw.sort(key=lambda row: (RUNS.index(row["scenario"]), row["seed"]))
    runs = {scenario: [row for row in raw if row["scenario"] == scenario] for scenario in RUNS}
    # In this model, all candidate lots in a serial tool group have the same
    # expected process time. SPT uses FIFO tie breaking and the same batch rule.
    runs["spt"] = runs["fifo"]
    baselines = {}
    for scenario in BASELINES:
        baselines[scenario] = {}
        for field in RESULT_FIELDS:
            stat = compute_confidence_interval([row[field] for row in runs[scenario]])
            baselines[scenario][field] = {
                "mean": stat.mean,
                "ci95": (stat.ci_95_low, stat.ci_95_high),
            }

    result = {
        "protocol": protocol,
        "baselines": baselines,
        "gates": summarize(runs, formal),
        "replications": raw,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "validation.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    with (args.output_dir / "metrics.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["baseline", "replications", *(field for name in RESULT_FIELDS for field in (name, name + "_ci95_low", name + "_ci95_high"))])
        for name, stats in baselines.items():
            writer.writerow([name, len(seeds), *(value for stat in stats.values() for value in (stat["mean"], *stat["ci95"]))])
    print(f"Results written to {args.output_dir}", flush=True)


if __name__ == "__main__":
    main()
