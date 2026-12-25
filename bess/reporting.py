"""Deterministic, standalone CSV and HTML experiment reports."""

from csv import writer
from dataclasses import dataclass
from html import escape
from io import StringIO
from typing import Iterable, Optional, Union

from .experiment import ASSUMPTIONS, DIAGNOSTIC, WITHHELD, Experiment, comparison_deltas
from .metrics import PerformanceReport
from .simulation import SimulationResult
from .version import VERSION


Value = Optional[Union[str, int, float]]


@dataclass(frozen=True)
class Quantity:
    key: str
    label: str
    unit: str
    value: Value


def case_summary(result: SimulationResult, performance: PerformanceReport) -> tuple[Quantity, ...]:
    """Share the same engineering totals across screen and export."""
    totals = result.totals
    values = [
        Quantity("status", "Case status", "", "Feasible" if result.feasible else "Infeasible · diagnostic"),
        Quantity("load", "Requested load", "kWh", totals.load_kwh),
        Quantity("served_load", "Served load", "kWh", totals.served_load_kwh),
        Quantity("solar_available", "Available solar", "kWh", totals.solar_kwh),
        Quantity("solar_used", "Non-curtailed solar", "kWh", totals.solar_used_kwh),
        Quantity("renewable_utilization", "Renewable utilization", "fraction", totals.renewable_utilization),
        Quantity("grid_import", "Grid import", "kWh", totals.grid_import_kwh),
        Quantity("grid_export", "Grid export", "kWh", totals.grid_export_kwh),
        Quantity("grid_peak", "Grid peak demand", "kW", performance.horizon.grid_peak_demand_kw),
        Quantity("curtailed_solar", "Solar curtailment", "kWh", totals.curtailed_solar_kwh),
        Quantity("conversion_loss", "Battery conversion loss", "kWh", totals.battery_loss_kwh),
        Quantity("storage_change", "Stored energy change", "kWh", totals.stored_energy_change_kwh),
        Quantity("unserved_load", "Unserved site load", "kWh", totals.unserved_load_kwh),
        Quantity("unserved_charge", "Unserved battery charge", "kWh", totals.unserved_battery_charge_kwh),
        Quantity("unallocated_surplus", "Unallocated surplus", "kWh", totals.unallocated_surplus_kwh),
        Quantity("violation_count", "Flagged intervals", "count", len(result.violations)),
        Quantity("balance_residual", "Energy balance residual", "kWh", totals.balance_residual_kwh),
    ]
    battery = performance.horizon.battery
    if battery is not None:
        values.extend((
            Quantity("ac_throughput", "AC-side throughput", "kWh", battery.ac_throughput_kwh),
            Quantity("battery_throughput", "Battery-side throughput", "kWh", battery.battery_throughput_kwh),
            Quantity("ac_peak_charge_rate", "Peak AC charge rate", "h^-1", battery.peak_ac_charge_per_h),
            Quantity("ac_peak_discharge_rate", "Peak AC discharge rate", "h^-1", battery.peak_ac_discharge_per_h),
            Quantity("battery_peak_charge_rate", "Peak battery-side charge rate", "h^-1",
                     battery.peak_battery_charge_per_h),
            Quantity("battery_peak_discharge_rate", "Peak battery-side discharge rate", "h^-1",
                     battery.peak_battery_discharge_per_h),
            Quantity("equivalent_full_cycles", "Equivalent full cycles", "count", battery.equivalent_full_cycles),
            Quantity("min_soc", "Minimum SOC", "fraction", battery.min_soc),
            Quantity("max_soc", "Maximum SOC", "fraction", battery.max_soc),
            Quantity("max_dod", "Maximum depth of discharge", "fraction", battery.max_depth_of_discharge),
            Quantity("soc_swing", "SOC swing", "fraction", battery.soc_swing),
            Quantity("battery_utilization", "Battery utilization", "fraction", battery.utilization_fraction),
            Quantity("round_trip_efficiency", "Matched round-trip efficiency", "fraction",
                     battery.round_trip_efficiency),
        ))
    return tuple(values)


def experiment_parameters(experiment: Experiment) -> tuple[Quantity, ...]:
    """Describe the applied inputs, including ratings and unrestricted directions."""
    inputs = experiment.inputs
    battery = inputs.battery
    parameters = [
        Quantity("scenario", "Scenario", "", inputs.scenario),
        Quantity("interval_minutes", "Interval", "min", inputs.interval_minutes),
        Quantity("max_import", "Grid import limit", "kW",
                 inputs.grid_limits.max_import_kw if inputs.grid_limits.max_import_kw is not None else "Unrestricted"),
        Quantity("max_export", "Grid export limit", "kW",
                 inputs.grid_limits.max_export_kw if inputs.grid_limits.max_export_kw is not None else "Unrestricted"),
        Quantity("battery", "Battery enabled", "", "Yes" if battery else "No"),
    ]
    if battery:
        parameters.extend((
            Quantity("nominal_energy", "Nominal energy", "kWh", battery.nominal_energy_kwh),
            Quantity("initial_soc", "Initial SOC", "fraction", inputs.initial_soc),
            Quantity("initial_energy", "Initial energy", "kWh", experiment.scenario.initial_energy_kwh),
            Quantity("soh", "SOH", "fraction", battery.soh),
            Quantity("charge_efficiency", "Charge efficiency", "fraction", battery.charge_efficiency),
            Quantity("discharge_efficiency", "Discharge efficiency", "fraction", battery.discharge_efficiency),
            Quantity("min_soc", "Minimum operating SOC", "fraction", battery.min_soc),
            Quantity("max_soc", "Maximum operating SOC", "fraction", battery.max_soc),
            Quantity("max_charge", "Battery charge power limit", "kW", battery.max_charge_kw),
            Quantity("max_discharge", "Battery discharge power limit", "kW", battery.max_discharge_kw),
        ))
    return tuple(parameters)


def _cases(experiment: Experiment):
    return (
        ("Baseline", experiment.baseline, experiment.baseline_performance),
        ("Scheduled", experiment.scheduled, experiment.scheduled_performance),
    )


def interval_rows(experiment: Experiment, result: SimulationResult) -> list[dict[str, Value]]:
    """Join the immutable input profiles to each output interval by position."""
    profiles = experiment.scenario.profiles
    records = []
    for row, load_kw, solar_kw in zip(result.intervals, profiles.load_kw, profiles.solar_kw):
        step = row.battery
        records.append({
            "start_utc": row.start.isoformat(),
            "end_utc": row.end.isoformat(),
            "load_kw": load_kw,
            "solar_kw": solar_kw,
            "battery_request_kw": row.battery_power_kw,
            "grid_import_kwh": row.grid_import_kwh,
            "grid_export_kwh": row.grid_export_kwh,
            "curtailed_solar_kwh": row.curtailed_solar_kwh,
            "unserved_load_kwh": row.unserved_load_kwh,
            "unserved_battery_charge_kwh": row.unserved_battery_charge_kwh,
            "unallocated_surplus_kwh": row.unallocated_surplus_kwh,
            "battery_ac_charge_kwh": step.grid_import_kwh if step else None,
            "battery_ac_discharge_kwh": step.grid_export_kwh if step else None,
            "battery_internal_charge_kwh": step.battery_charge_kwh if step else None,
            "battery_internal_discharge_kwh": step.battery_discharge_kwh if step else None,
            "battery_loss_kwh": step.loss_kwh if step else None,
            "start_storage_kwh": step.initial_energy_kwh if step else None,
            "end_storage_kwh": step.final_energy_kwh if step else None,
            "end_soc_fraction": step.soc if step else None,
            "balance_residual_kwh": row.balance_residual_kwh,
            "status": "Feasible" if row.feasible else "Infeasible · diagnostic",
        })
    return records


def _metadata(experiment: Experiment) -> tuple[Quantity, ...]:
    return (
        Quantity("version", "Software version", "", VERSION),
        Quantity("data_source", "Data source", "", experiment.source),
        Quantity("comparison_status", "Comparison", "",
                 "Both cases feasible" if experiment.comparable else WITHHELD),
    )


def _unit(key: str) -> str:
    suffix = key.rsplit("_", 1)[-1]
    return {"kw": "kW", "kwh": "kWh", "fraction": "fraction"}.get(suffix, "")


def render_csv(experiment: Experiment) -> str:
    """Export a tidy ledger with one value per row and explicit units."""
    stream = StringIO(newline="")
    rows = writer(stream, lineterminator="\n")
    rows.writerow(("section", "case", "start_utc", "end_utc", "quantity", "value", "unit"))
    for section, entries in (("metadata", _metadata(experiment)), ("input", experiment_parameters(experiment))):
        for item in entries:
            rows.writerow((section, "", "", "", item.key, item.value, item.unit))
    for section, notes in (("assumption", ASSUMPTIONS), ("limitation", experiment.limitations)):
        for index, note in enumerate(notes, 1):
            rows.writerow((section, "", "", "", index, note, ""))
    for case, result, performance in _cases(experiment):
        if not result.feasible:
            rows.writerow(("diagnostic", case, "", "", "warning", DIAGNOSTIC, ""))
        for item in case_summary(result, performance):
            rows.writerow(("summary", case, "", "", item.key, item.value, item.unit))
        for row in interval_rows(experiment, result):
            for key, value in row.items():
                if key not in ("start_utc", "end_utc"):
                    rows.writerow(("interval", case, row["start_utc"], row["end_utc"], key, value, _unit(key)))
        for violation in result.violations:
            for key in ("unserved_load_kwh", "unserved_battery_charge_kwh", "unallocated_surplus_kwh"):
                rows.writerow(("violation", case, violation.start.isoformat(), violation.end.isoformat(),
                               key, getattr(violation, key), "kWh"))
    deltas = comparison_deltas(experiment)
    if deltas is not None:
        for key, value in deltas.items():
            rows.writerow(("comparison", "Scheduled minus baseline", "", "", key, value, _unit(key)))
    return stream.getvalue()


def _table(headers: Iterable[str], rows: Iterable[Iterable[Value]]) -> str:
    def cells(values, tag):
        return "".join(
            f"<{tag}>{escape(str(value)) if value is not None else 'Unavailable'}</{tag}>"
            for value in values
        )

    body = "".join(f"<tr>{cells(row, 'td')}</tr>" for row in rows)
    return f'<div class="scroll"><table><thead><tr>{cells(headers, "th")}</tr></thead><tbody>{body}</tbody></table></div>'


def _quantity_table(items: Iterable[Quantity]) -> str:
    return _table(("Quantity", "Value", "Unit"), ((m.label, m.value, m.unit) for m in items))


def render_html(experiment: Experiment) -> str:
    """Export a self-contained, escaped HTML report with an interval ledger."""
    sections = [_quantity_table((*_metadata(experiment), *experiment_parameters(experiment)))]
    deltas = comparison_deltas(experiment)
    sections.append("<h2>Comparative metrics</h2>")
    if deltas is None:
        sections.append(f'<p class="warning">{escape(WITHHELD)}</p>')
    else:
        sections.append(_table(("Scheduled minus baseline", "Value", "Unit"),
                               ((key.replace("_", " "), value, _unit(key)) for key, value in deltas.items())))

    for name, result, performance in _cases(experiment):
        sections.append(f"<h2>{name}</h2>")
        if not result.feasible:
            sections.append(f'<p class="warning">{escape(DIAGNOSTIC)}</p>')
        sections.append(_quantity_table(case_summary(result, performance)))
        if result.violations:
            sections.append("<h3>Constraint violations</h3>")
            sections.append(_table(
                ("Start UTC", "End UTC", "Unserved load (kWh)", "Unserved charge (kWh)", "Surplus (kWh)"),
                ((v.start.isoformat(), v.end.isoformat(), v.unserved_load_kwh,
                  v.unserved_battery_charge_kwh, v.unallocated_surplus_kwh) for v in result.violations),
            ))
        details = interval_rows(experiment, result)
        sections.append(
            "<details><summary>View interval ledger</summary>"
            + _table((key.replace("_", " ") for key in details[0]), (row.values() for row in details))
            + "</details>"
        )

    for label, notes in (("Model assumptions", ASSUMPTIONS), ("Data and model limitations", experiment.limitations)):
        sections.append(f"<h2>{label}</h2><ul>" + "".join(f"<li>{escape(note)}</li>" for note in notes) + "</ul>")
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BESS Experiment Report</title><style>
body{margin:0;background:#faf9f5;color:#1c2925;font:1rem/1.55 system-ui,sans-serif}
header{background:#202d29;color:#fff;padding:1.5rem clamp(1rem,6vw,5rem);border-bottom:4px solid #128363}
main{max-width:72rem;margin:auto;padding:1.5rem}
.scroll{overflow:auto;background:#fff}table{border-collapse:collapse;width:100%;text-align:left}
th,td{padding:.55rem .75rem;border-bottom:1px solid #dce2dc;white-space:nowrap}
th{background:#e7f2eb}h2{margin-top:2rem}details{margin-top:1rem}summary{cursor:pointer;color:#087054}
.warning{border-left:4px solid #ad571c;background:#fff1e5;padding:.8rem}
</style></head><body><header><h1>BESS Experiment Report</h1></header><main>""" + "".join(
        sections
    ) + "</main></body></html>\n"
