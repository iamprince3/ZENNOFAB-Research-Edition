"""Reproduce the preregistered Milestone 10 variants or replay a saved study."""
import argparse
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from bess.degradation import LinearAgingModel
from bess.forecast import Uncertainty
from bess.reliability import AdaptiveSettings
from bess.risk_experiment import MSEDCL
from bess.robust import S4, RobustSettings
from bess.robust_experiment import Selection, evaluate_robust, export_robust, load_robust
from examples.uncertainty_benchmark import benchmark


def protocol(count):
    cfg = benchmark(count)
    robust, rules, adaptive = RobustSettings(), Selection(), AdaptiveSettings()
    yield "Reference", (cfg, robust, rules, adaptive)
    zero = Uncertainty(count=count, solar_sigma=0, load_sigma=0, aging_sigma=0, temperature_sigma=0)
    yield "Zero error", (replace(cfg, uncertainty=zero), robust, rules, adaptive)
    biased = replace(cfg.uncertainty, solar_bias=-.2, load_bias=.1)
    yield "Biased load and solar", (replace(cfg, uncertainty=biased), robust, rules, adaptive)
    yield "60% SOH", (replace(cfg,battery=replace(cfg.battery,soh=.6)),robust,rules,adaptive)
    yield "High cycle wear", (replace(cfg,aging=LinearAgingModel(cycle_loss_per_efc=.001)),robust,rules,adaptive)
    yield "MSEDCL partial", (replace(cfg, tariff_kind=MSEDCL, replacement=18000), robust,rules,
                            AdaptiveSettings(cost_overrun=300))
    guarded = replace(robust,reserve_kwh=15,charge_headroom_kw=5,discharge_headroom_kw=5,
                      import_headroom_kw=30,confidence=.9,tail_weight=.75)
    yield "Guarded settings", (cfg,guarded,rules,adaptive)
    yield "Aggressive grid headroom", (cfg,replace(guarded,import_headroom_kw=40),rules,adaptive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--suite",action="store_true")
    parser.add_argument("--replay",type=Path)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    cases = protocol(args.count)
    if args.replay:
        cases = [("Replay", load_robust(args.replay.read_bytes()))]
    elif not args.suite:
        cases = [next(cases)]
    for index,(label,setup) in enumerate(cases):
        start = perf_counter()
        r,_ = evaluate_robust(*setup)
        elapsed = perf_counter()-start
        summary = {key:(data["feasible"],data["cost"] and round(data["cost"]["mean"],5),
                        data["cost"] and round(data["cost"]["cvar"],5))
                   for key,data in r["robust_summary"].items()}
        paired = {key:(data["common"], data["gained"], data["lost"],
                        data["cost_delta"] and round(data["cost_delta"]["mean"],6))
                  for key,data in r["paired_vs_adaptive"].items()}
        status = {key:d["status"] for key,d in r["designs"].items()}
        print(label, f"{elapsed:.3f} s", "inside design", r["robust_in_design_count"], flush=True)
        print("SUMMARY",summary,flush=True)
        print("PAIRED",paired,flush=True)
        print("STATUS",status,"NOMINATION",r["recommendation"]["pilot_candidate"],
              "RECOMMENDATION",r["recommendation"]["validated_candidate"],flush=True)
        print("STRESS",[(s["name"], s["results"][S4]["feasible"], s["results"]["S3-A Adaptive"]["feasible"])
                        for s in r["scenarios"][-3:]],flush=True)
        if args.output and index==0:
            args.output.write_text(export_robust(r),encoding="utf-8")


if __name__=="__main__":
    main()
