"""Print paired synthetic scenario results and all unresolved energy quantities."""

from argparse import ArgumentParser
from typing import Optional, Sequence

from bess import SimulationResult, analyze
from bess.scenarios import compare_scenario, industrial_scenarios


def _print_case(name: str, case: str, result: SimulationResult) -> None:
    totals = result.totals
    peak = analyze(result).horizon.grid_peak_demand_kw
    utilization = totals.renewable_utilization
    used = f"{utilization:.1%}" if utilization is not None else "n/a"
    violations = result.violations
    print(
        f"{name:<21} {case:<9} {totals.grid_import_kwh:>6.1f} {totals.grid_export_kwh:>6.1f}"
        f" {totals.curtailed_solar_kwh:>7.1f} {used:>7} {peak:>6.1f}"
        f" {totals.unserved_load_kwh:>8.1f} {totals.unserved_battery_charge_kwh:>8.1f}"
        f" {totals.unallocated_surplus_kwh:>8.1f} {len(violations):>5}"
        f" {totals.balance_residual_kwh:>10.2e}"
    )


def main(argv: Optional[Sequence[str]] = None) -> None:
    """Compare scheduled and no-battery cases at the selected cadence."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=int, choices=(15, 60), default=60)
    args = parser.parse_args(argv)
    print(f"Synthetic industrial scenarios, {args.minutes}-minute intervals")
    print("Energy columns in kWh, peak in kW. Solar use includes exports.")
    print("Scenario              Case       Import Export Curtail PV used   Peak"
          " Load gap Chg gap  Surplus Flags   Residual")
    for scenario in industrial_scenarios(args.minutes):
        comparison = compare_scenario(scenario)
        _print_case(comparison.name, "baseline", comparison.baseline)
        _print_case(comparison.name, "scheduled", comparison.scheduled)


if __name__ == "__main__":
    main()
