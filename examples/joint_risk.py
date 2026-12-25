"""Replay preregistered synthetic INR operating and import-price risks."""

import argparse
from dataclasses import replace
import json
from pathlib import Path
from time import perf_counter

from bess.adaptive import ADAPTIVE
from bess.robust import S4
from bess.robust_experiment import evaluate_robust, export_robust
from examples.india_benchmark import INDIA_ADAPTIVE, india_config


def studies(count=100):
    """Common operating draws isolate the effect of adding hypothetical price uncertainty."""
    reference = india_config(count)
    operating = replace(reference.uncertainty, seed=14915)
    yield "Operating risk only", replace(reference, uncertainty=operating)
    yield "Joint operating and price risk", replace(reference, uncertainty=replace(operating, price_sigma=.25))
    yield "Partial MSEDCL fixed schedule", replace(india_config(count, regulated=True), uncertainty=operating)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--count", default=100, type=int)
    args = parser.parse_args()
    start = perf_counter()
    evidence = {}
    for name, config in studies(args.count):
        report, _ = evaluate_robust(config, adaptive=INDIA_ADAPTIVE)
        evidence[name] = json.loads(export_robust(report))
        print(name, {key: (report["robust_summary"][key]["feasible"],
                           report["robust_summary"][key]["cost"]) for key in (ADAPTIVE, S4)}, flush=True)
        screened = report["recommendation"]["validated_candidate"]
        print("Paired", report["paired_vs_adaptive"][S4], "Screen", screened, flush=True)
    if args.output:
        args.output.write_text(json.dumps(evidence, allow_nan=False, indent=2), encoding="utf-8")
    print(f"Elapsed {perf_counter() - start:.3f} s", flush=True)


if __name__ == "__main__":
    main()
