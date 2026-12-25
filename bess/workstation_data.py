"""Prepare site input and interval display data without altering simulation results."""

import csv
from dataclasses import dataclass
from datetime import datetime
from io import StringIO
from math import isclose

from .dispatch import TOL
from .simulation import IntervalResult, SimulationResult
from .studio import SITE_FIELDS, site_csv


def manual_site_csv(rows, minutes):
    """Serialize manually entered rows and apply the same checks as a CSV upload."""
    stream = StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(SITE_FIELDS)
    writer.writerows(rows)
    payload = stream.getvalue()
    site_csv(payload, minutes)
    return payload


@dataclass(frozen=True)
class IntervalFlow:
    start_utc: datetime
    solar_kw: float
    solar_to_bus_kw: float
    grid_import_kw: float
    grid_export_kw: float
    battery_request_kw: float
    battery_discharge_kw: float | None
    battery_charge_kw: float | None
    load_requested_kw: float
    load_served_kw: float
    curtailed_solar_kw: float
    unserved_load_kwh: float
    unserved_charge_kwh: float
    unallocated_surplus_kwh: float
    end_soc: float | None
    balance_ok: bool
    feasible: bool


def interval_flow(row: IntervalResult) -> IntervalFlow:
    """Use AC ledger totals and withhold actual battery direction for diagnostic rows."""
    hours = row.duration_h
    residual_ok = isclose(row.balance_residual_kwh, 0, abs_tol=TOL)
    feasible = row.feasible and residual_ok
    return IntervalFlow(
        start_utc=row.start,
        solar_kw=row.solar_kwh / hours,
        solar_to_bus_kw=(row.solar_kwh - row.curtailed_solar_kwh) / hours,
        grid_import_kw=row.grid_import_kwh / hours,
        grid_export_kw=row.grid_export_kwh / hours,
        battery_request_kw=row.battery_power_kw,
        battery_discharge_kw=max(0.0, row.battery_power_kw) if feasible else None,
        battery_charge_kw=max(0.0, -row.battery_power_kw) if feasible else None,
        load_requested_kw=row.load_kwh / hours,
        load_served_kw=(row.load_kwh - row.unserved_load_kwh) / hours,
        curtailed_solar_kw=row.curtailed_solar_kwh / hours,
        unserved_load_kwh=row.unserved_load_kwh,
        unserved_charge_kwh=row.unserved_battery_charge_kwh,
        unallocated_surplus_kwh=row.unallocated_surplus_kwh,
        end_soc=row.battery.soc if row.battery is not None and feasible else None,
        balance_ok=residual_ok,
        feasible=feasible,
    )


def balanced_schedule(result: SimulationResult) -> bool:
    """Check both the window and the individual intervals before calling a run successful."""
    return (result.feasible and isclose(result.totals.balance_residual_kwh, 0, abs_tol=TOL)
            and all(isclose(row.balance_residual_kwh, 0, abs_tol=TOL) for row in result.intervals))
