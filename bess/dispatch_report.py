"""Generate auditable interval explanations and an offline JSON experiment record."""
from dataclasses import asdict
import json

from .dispatch import STRATEGIES, TOL
from .degradation import LinearAgingModel
from .version import VERSION


def decision_rows(strategy, case, tariff, run, terminal_soc):
    rows = []
    unit = tariff.currency.lower()
    replay = run["replay"]
    spec, grid = case.battery, case.grid_limits
    for t, row in enumerate(replay.intervals):
        p = row.battery_power_kw
        limits = []
        for label, measured, limit in (
            ("charge power", -p, spec.max_charge_kw), ("discharge power", p, spec.max_discharge_kw),
            ("SOC floor", row.battery.soc, spec.min_soc), ("SOC ceiling", row.battery.soc, spec.max_soc),
            ("import cap", row.grid_import_kwh/row.duration_h, grid.max_import_kw),
            ("export cap", row.grid_export_kwh/row.duration_h, grid.max_export_kw),
            ("window peak", row.grid_import_kwh/row.duration_h, run["costs"]["peak_kw"]),
        ):
            if limit is not None and abs(measured-limit) < TOL:
                limits.append(label)
        if t == len(replay.intervals)-1:
            limits.append(f"terminal SOC {terminal_soc:.1%}")
        action = "Charge" if p < -TOL else "Discharge" if p > TOL else "Idle"
        net = (row.load_kwh-row.solar_kwh)/row.duration_h
        if strategy == STRATEGIES[0]:
            reason = f"Track site net load of {net:.3f} kW while reserving terminal reachability."
        else:
            reason = {"Charge": "Store energy for later intervals or the terminal requirement.",
                      "Discharge": "Supply the site or export using stored energy.",
                      "Idle": "The chosen optimum needs no battery transfer here."}[action]
            reason += " Objective includes " + ("bill and modeled wear." if strategy == STRATEGIES[2] else "the window bill only.")
        interval_bill = row.grid_import_kwh*tariff.buy[t]-row.grid_export_kwh*tariff.sell
        aging = run["aging"].history
        rows.append(dict(utc=row.start.isoformat(), action=action, battery_kw=p,
                         load_kw=case.profiles.load_kw[t], solar_kw=case.profiles.solar_kw[t],
                         import_rate=tariff.buy[t], grid_import_kwh=row.grid_import_kwh,
                         grid_export_kwh=row.grid_export_kwh, curtailed_kwh=row.curtailed_solar_kwh,
                         end_soc=row.battery.soc,
                         constraints=", ".join(limits) or "No listed limit binding", reason=reason,
                         **{f"interval_energy_bill_{unit}":interval_bill,
                            f"interval_wear_{unit}":tariff.replacement*(aging[t+1].cumulative.capacity_loss_kwh-
                                                                    aging[t].cumulative.capacity_loss_kwh)}))
    return rows


def experiment_record(case, tariff, terminal_soc, outcome, *, billing_scope="Synthetic study window"):
    baseline, base, runs = outcome
    return dict(version=VERSION, scenario=case.name, source="Deterministic synthetic scenario",
                currency=tariff.currency, billing_scope=billing_scope,
                scope="Perfect foresight. Operating benefit excludes capital recovery.",
                temperature_c=25, aging_model=LinearAgingModel.provenance,
                aging_parameters=asdict(LinearAgingModel()), battery=asdict(case.battery),
                grid=asdict(case.grid_limits), initial_energy_kwh=case.initial_energy_kwh,
                terminal_soc=terminal_soc, tariff=asdict(tariff),
                interval_hours=baseline.intervals[0].duration_h,
                profile=[dict(utc=t.isoformat(), load_kw=l, solar_kw=s) for t,l,s in
                         zip(case.profiles.timestamps, case.profiles.load_kw, case.profiles.solar_kw)],
                baseline=dict(feasible=baseline.feasible, costs=base, totals=asdict(baseline.totals),
                              violations=[dict(utc=v.start.isoformat(), unmet_load_kwh=v.unserved_load_kwh)
                                          for v in baseline.violations]),
                strategies={name: dict(status=r["status"], costs=r.get("costs"),
                                       intervals=decision_rows(name, case, tariff, r, terminal_soc) if "replay" in r else [])
                            for name, r in runs.items()})


def report_json(record):
    return json.dumps(record, indent=2, allow_nan=False)
