"""Reproduce the nine Day 07 synthetic experiments from the repository root."""
from dataclasses import replace
from bess.dispatch import dispatch, time_tariff
from bess.experiment import scenario_template
from bess.grid import GridLimits


def benchmarks():
    for label, preset in (("Flat", "Normal"), ("High peak", "Normal"), ("High solar", "Excess solar"),
                          ("Zero export", "Zero export"), ("Limited import", "Limited import"),
                          ("High wear", "Normal"), ("Reduced SOH", "Reduced SOH"),
                          ("No economic benefit", "Normal"), ("Infeasible", "Normal")):
        case = scenario_template(preset, 60)
        if label == "Infeasible":
            case = replace(case, grid_limits=GridLimits(0, 0))
        if label == "No economic benefit":
            case = replace(case, profiles=replace(case.profiles, solar_kw=(0,)*4))
        flat = label in ("Flat", "No economic benefit")
        tariff = time_tariff(case.profiles, .1, .1 if flat else .5, 11, 13, .04,
                             0 if flat else .5, 12000 if label == "High wear" else 200)
        target = case.initial_energy_kwh/case.battery.available_energy_kwh
        yield label, case, tariff, target


if __name__ == "__main__":
    for label, case, tariff, target in benchmarks():
        _, base, runs = dispatch(case, tariff, target)
        display = "Extreme wear stress (USD 12,000/kWh)" if label == "High wear" else label
        print(display, "baseline USD", base and round(base["bill_usd"], 4))
        for name, run in runs.items():
            print(name, run["status"], {k: None if v is None else round(v, 6)
                  for k,v in run.get("costs", {}).items()})
