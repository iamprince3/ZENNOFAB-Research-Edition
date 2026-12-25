"""Repeatable Milestone 09 verification and export."""
import argparse
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from bess.degradation import LinearAgingModel
from bess.forecast import Uncertainty
from bess.reliability import AdaptiveSettings, evaluate_adaptive, export_adaptive, load_adaptive
from bess.risk_experiment import MSEDCL
from examples.uncertainty_benchmark import benchmark


def configurations(count):
    base = benchmark(count)
    u = base.uncertainty
    yield "Reference", base, AdaptiveSettings()
    yield "Revisions every 2 intervals", base, AdaptiveSettings(2)
    yield "Revisions every 4 intervals", base, AdaptiveSettings(4)
    yield "Zero error", replace(base, uncertainty=Uncertainty(count=count, solar_sigma=0, load_sigma=0,
        aging_sigma=0, temperature_sigma=0)), AdaptiveSettings()
    yield "Systematic bias", replace(base, uncertainty=replace(u, solar_bias=-.2, load_bias=.1)), AdaptiveSettings()
    yield "60% SOH", replace(base, battery=replace(base.battery, soh=.6)), AdaptiveSettings()
    yield "High wear coefficient", replace(base, aging=LinearAgingModel(cycle_loss_per_efc=.001)), AdaptiveSettings()
    yield "MSEDCL partial", replace(base, tariff_kind=MSEDCL, replacement=18000), AdaptiveSettings(cost_overrun=300)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--suite", action="store_true")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    studies = configurations(args.count)
    if args.replay:
        studies = [("Replay", *load_adaptive(args.replay.read_bytes()))]
    elif not args.suite:
        studies = [next(studies)]
    for index, (label, config, settings) in enumerate(studies):
        start = perf_counter()
        report, latency = evaluate_adaptive(config, settings)
        print(label, f"{perf_counter()-start:.3f} s", "SOLVER", latency, flush=True)
        print({k:(v["feasible"], v["conditional_cost"] and round(v["conditional_cost"]["mean"],4))
               for k,v in report["summary"]["strategies"].items()}, flush=True)
        pairs = report["summary"]["pairing"]
        print("PAIRED", pairs, "ORACLE FAILURES", report["summary"]["oracle_infeasible"], flush=True)
        print("STRESS", {s["name"]:{k:v["feasible"] for k,v in s["results"].items()}
                         for s in report["scenarios"][-3:]}, flush=True)
        if args.output and index == 0:
            args.output.write_text(export_adaptive(report), encoding="utf-8")


if __name__ == "__main__":
    main()
