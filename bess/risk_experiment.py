"""Portable, versioned configuration for the uncertainty laboratory."""
from dataclasses import asdict, dataclass, replace
import json

from .battery import BatterySpec, _require_finite
from .degradation import LinearAgingModel
from .dispatch import time_tariff
from .experiment import scenario_template, stored_energy_at_soc
from .forecast import Forecast, Uncertainty
from .grid import GridLimits
from .risk import evaluate
from .tariffs import HT_SCOPE, ORDER, msedcl_ht_industry
from .version import VERSION
from .runtime import bound_study, load_user_json

MSEDCL = "MSEDCL HT I(A)"
CUSTOM = ("Custom USD", "Custom INR")


@dataclass(frozen=True)
class RiskExperiment:
    scenario: str
    minutes: int
    battery: BatterySpec
    grid: GridLimits
    initial_soc: float
    uncertainty: Uncertainty
    tariff_kind: str = CUSTOM[0]
    off_peak: float = 0.10
    peak: float = 0.50
    peak_start_utc: int = 11
    peak_end_utc: int = 13
    export: float = 0.04
    demand: float = 0.50
    replacement: float = 200.0
    power_factor: float = 0.95
    temperature_c: float = 25.0
    aging: LinearAgingModel = LinearAgingModel()

    def prepare(self):
        template = scenario_template(self.scenario, self.minutes)
        p = template.profiles
        n = self.uncertainty.horizon
        if n > len(p.timestamps):
            raise ValueError("Horizon exceeds the available synthetic profile.")
        p = replace(p, timestamps=p.timestamps[:n], load_kw=p.load_kw[:n], solar_kw=p.solar_kw[:n])
        case = replace(template, profiles=p, battery=self.battery, grid_limits=self.grid,
                       initial_energy_kwh=stored_energy_at_soc(self.battery, self.initial_soc), battery_power_kw=None)
        if self.tariff_kind == MSEDCL:
            if self.uncertainty.price_sigma != 0:
                raise ValueError("The MSEDCL schedule is fixed. Use a custom tariff to vary prices.")
            tariff = msedcl_ht_industry(p, power_factor=self.power_factor, replacement_inr=self.replacement)
        elif self.tariff_kind in CUSTOM:
            tariff = time_tariff(p, self.off_peak, self.peak, self.peak_start_utc,
                                 self.peak_end_utc, self.export, self.demand, self.replacement,
                                 currency=self.tariff_kind.split()[-1])
        else:
            raise ValueError("Unknown tariff selection.")
        return case, Forecast(p, tariff, self.aging, self.temperature_c)

    def run(self):
        case, forecast = self.prepare()
        result = evaluate(case, forecast, self.uncertainty)
        return dict(version=VERSION, schema=1, config=asdict(self), currency=forecast.tariff.currency,
                    source="Deterministic synthetic industrial profile; assumed uncertainty",
                    billing_scope=HT_SCOPE if self.tariff_kind == MSEDCL else "Hypothetical study-window settlement",
                    tariff_source=ORDER if self.tariff_kind == MSEDCL else "User-configured synthetic rates",
                    issued=dict(utc=[t.isoformat() for t in forecast.profiles.timestamps],
                                load_kw=forecast.profiles.load_kw, solar_kw=forecast.profiles.solar_kw,
                                import_rates=forecast.tariff.buy, temperature_c=forecast.temperature_c),
                    **result)


def export_json(report):
    """Persist the inputs, frozen schedules and paired outputs without runtime metadata."""
    plans = {name: asdict(plan) for name, plan in report["plans"].items()}
    return json.dumps(dict(report, plans=plans), allow_nan=False, indent=2)


def load_config(payload):
    """Decode a report, then rebuild and validate its configuration without trusting results."""
    report = load_user_json(payload)
    if not isinstance(report, dict) or report.get("schema") != 1:
        raise ValueError("Expected a Milestone 08 experiment JSON with schema 1.")
    try:
        raw = dict(report["config"])
        if not isinstance(raw.get("scenario"), str):
            raise ValueError("Scenario must be a name.")
        for name in ("power_factor", "off_peak", "peak", "export", "demand", "replacement", "temperature_c"):
            _require_finite(name, raw[name])
        raw["battery"] = BatterySpec(**raw["battery"])
        raw["grid"] = GridLimits(**raw["grid"])
        raw["uncertainty"] = Uncertainty(**raw["uncertainty"])
        raw["aging"] = LinearAgingModel(**raw["aging"])
        config = RiskExperiment(**raw)
        bound_study(config.uncertainty)
        config.prepare()
        return config
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Experiment configuration is missing or invalid.") from exc
