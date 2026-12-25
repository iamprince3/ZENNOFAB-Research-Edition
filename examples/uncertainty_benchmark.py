"""Reproduce the primary paired scenario benchmark or replay any exported configuration."""
import argparse
from pathlib import Path
from time import perf_counter

from bess.experiment import default_inputs
from bess.forecast import Uncertainty
from bess.grid import GridLimits
from bess.risk_experiment import RiskExperiment, export_json, load_config


def benchmark(count=100):
    inputs = default_inputs("Normal", 60)
    return RiskExperiment(inputs.scenario, inputs.interval_minutes, inputs.battery,
                          GridLimits.zero_export(75), inputs.initial_soc, Uncertainty(count=count))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = load_config(args.replay.read_bytes()) if args.replay else benchmark(args.count)
    start = perf_counter()
    report = config.run()
    print(f"Evaluated {len(report['scenarios'])} paired scenarios in {perf_counter()-start:.3f} s")
    for name, row in report["summary"].items():
        print(name, row)
    print("Errors", report["forecast_errors"])
    for scenario in report["scenarios"][-3:]:
        print(scenario["name"], {name: (r["feasible"], r.get("unserved_load_kwh"),
               r.get("unserved_charge_kwh"), r.get("unallocated_surplus_kwh"))
               for name, r in scenario["results"].items()})
    if args.output:
        args.output.write_text(export_json(report), encoding="utf-8")


if __name__ == "__main__":
    main()
