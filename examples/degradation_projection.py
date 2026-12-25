"""Run a reproducible 30-day sensitivity calculation from the synthetic day."""

from bess.degradation import LinearAgingModel, analyze_degradation
from bess.experiment import default_inputs, run_experiment


def main() -> None:
    result = run_experiment(default_inputs()).scheduled
    projection = analyze_degradation(
        result, LinearAgingModel(), temperature_c=25, profile_repetitions=30,
        replacement_cost_usd_per_kwh=200,
    )
    final = projection.projection[-1]
    print(projection.provenance)
    print(f"Elapsed days: {final.elapsed_hours / 24:g}; effective cell temperature: {projection.temperature_c:g} °C")
    print(f"Internal throughput: {final.battery_throughput_kwh:.2f} kWh; EFC: {final.equivalent_full_cycles:.3f}")
    print(f"Calendar fade: {100 * final.calendar_loss_fraction:.6f} pp")
    print(f"Cycle fade: {100 * final.cycle_loss_fraction:.6f} pp")
    print(f"Projected SOH: {final.projected_soh:.6%}; capacity loss: {final.capacity_loss_kwh:.6f} kWh")
    print(f"Cost proxy: USD {final.estimated_cost_usd:.2f}")
    print(f"Replay conversion loss: {result.totals.battery_loss_kwh:.2f} kWh; "
          f"energy balance residual: {result.totals.balance_residual_kwh:.2e} kWh")


if __name__ == "__main__":
    main()
