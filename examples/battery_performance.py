"""Report simulated battery performance at hourly and 15-minute resolution."""

from bess import BatterySpec, analyze, simulate
from bess.synthetic import synthetic_day


def main() -> None:
    """Replay the same synthetic day at two cadences and print its daily metrics."""
    spec = BatterySpec(100, 25, 25, charge_efficiency=0.9, discharge_efficiency=0.8,
                       soh=0.8, min_soc=0.1, max_soc=0.9)
    for minutes in (60, 15):
        profiles, schedule = synthetic_day(minutes)
        result = simulate(profiles, battery=spec, initial_energy_kwh=40, battery_power_kw=schedule)
        daily = analyze(result).daily[0]
        battery = daily.battery
        print(f"Synthetic day, {minutes}-minute intervals")
        print(
            f"  AC charge/discharge/throughput: {battery.ac_charge_kwh:.2f}/"
            f"{battery.ac_discharge_kwh:.2f}/{battery.ac_throughput_kwh:.2f} kWh"
        )
        print(
            f"  Battery-side charge/discharge/throughput: {battery.battery_charge_kwh:.2f}/"
            f"{battery.battery_discharge_kwh:.2f}/{battery.battery_throughput_kwh:.2f} kWh"
        )
        print(
            f"  SOC min/max: {battery.min_soc:.2%}/{battery.max_soc:.2%}; "
            f"max DoD: {battery.max_depth_of_discharge:.2%}; swing: {battery.soc_swing:.2%}"
        )
        print(
            f"  Peak charge/discharge rates: {battery.peak_charge_per_h:.3f}/"
            f"{battery.peak_discharge_per_h:.3f} h^-1; utilization: "
            f"{battery.active_hours:g}/{daily.covered_hours:g} h = {battery.utilization_fraction:.2%}"
        )
        efficiency = battery.round_trip_efficiency
        efficiency_label = f"{efficiency:.2%}" if efficiency is not None else "unavailable"
        print(
            f"  EFC: {battery.equivalent_full_cycles:.3f}; round-trip efficiency: {efficiency_label}; "
            f"grid peak: {daily.grid_peak_demand_kw:.2f} kW; loss: {battery.conversion_loss_kwh:.2f} kWh"
        )
        print(f"  Site balance residual: {result.totals.balance_residual_kwh:.2e} kWh")


if __name__ == "__main__":
    main()
