"""Illustrative charge, idle and discharge using synthetic inputs."""

from bess import BatterySpec, step


def main() -> None:
    spec = BatterySpec(
        nominal_energy_kwh=100.0,
        max_charge_kw=25.0,
        max_discharge_kw=25.0,
        charge_efficiency=0.9,
        discharge_efficiency=0.8,
        soh=0.8,
        min_soc=0.1,
        max_soc=0.9,
    )
    energy = 40.0
    print(f"Available capacity: {spec.available_energy_kwh:.2f} kWh")
    for label, power_kw in (("charge", -20.0), ("idle", 0.0), ("discharge", 14.4)):
        result = step(spec, energy, power_kw, duration_h=1.0)
        energy = result.final_energy_kwh
        print(
            f"{label:>9}: stored={energy:.2f} kWh  SOC={result.soc:.1%}"
            f"  import={result.grid_import_kwh:.2f} kWh"
            f"  export={result.grid_export_kwh:.2f} kWh"
            f"  loss={result.loss_kwh:.2f} kWh"
            f"  residual={result.balance_residual_kwh:.2e} kWh"
        )


if __name__ == "__main__":
    main()
