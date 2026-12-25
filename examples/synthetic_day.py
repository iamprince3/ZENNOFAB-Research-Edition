"""Print both simulated cases and optionally export the synthetic input CSV."""

from argparse import ArgumentParser
from csv import writer
from pathlib import Path
from typing import Optional, Sequence

from bess import BatterySpec, EnergyProfiles, SimulationResult, simulate
from bess.synthetic import synthetic_day


def write_synthetic_csv(path: Path, profiles: EnergyProfiles, schedule: Sequence[float]) -> None:
    """Export the example's aligned inputs with UTC timestamps and clear units."""
    hours = profiles.interval.total_seconds() / 3600
    with path.open("w", encoding="utf-8", newline="") as stream:
        rows = writer(stream, lineterminator="\n")
        rows.writerow((
            "data_source", "timestamp_utc", "interval_hours", "power_unit",
            "industrial_load_kw", "solar_generation_kw", "battery_power_kw",
        ))
        for time, load, solar, battery in zip(
            profiles.timestamps, profiles.load_kw, profiles.solar_kw, schedule
        ):
            rows.writerow(("synthetic", time.isoformat(), hours, profiles.power_unit,
                           load, solar, battery))


def _print_result(label: str, result: SimulationResult) -> None:
    totals = result.totals
    print(
        f"{label}: load={totals.load_kwh:.2f} kWh, solar={totals.solar_kwh:.2f} kWh, "
        f"grid import={totals.grid_import_kwh:.2f} kWh, grid export={totals.grid_export_kwh:.2f} kWh, "
        f"battery loss={totals.battery_loss_kwh:.2f} kWh, "
        f"stored change={totals.stored_energy_change_kwh:.2f} kWh, "
        f"residual={totals.balance_residual_kwh:.2e} kWh"
    )
    if result.soc_history:
        soc = [fraction for _, fraction in result.soc_history]
        print(f"SOC: start={soc[0]:.1%}, min={min(soc):.1%}, max={max(soc):.1%}, end={soc[-1]:.1%}")


def main(argv: Optional[Sequence[str]] = None) -> None:
    """Compare the same site with and without the example battery schedule."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Write the synthetic input dataset to this path.")
    args = parser.parse_args(argv)
    profiles, schedule = synthetic_day()
    if args.csv is not None:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        write_synthetic_csv(args.csv, profiles, schedule)

    spec = BatterySpec(
        nominal_energy_kwh=100.0, max_charge_kw=25.0, max_discharge_kw=25.0,
        charge_efficiency=0.9, discharge_efficiency=0.8, soh=0.8,
        min_soc=0.1, max_soc=0.9,
    )
    print("Synthetic 24-hour industrial site (UTC)")
    _print_result("No battery", simulate(profiles))
    _print_result(
        "With battery",
        simulate(profiles, battery=spec, initial_energy_kwh=40.0, battery_power_kw=schedule),
    )


if __name__ == "__main__":
    main()
