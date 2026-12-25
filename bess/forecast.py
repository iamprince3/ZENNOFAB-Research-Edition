"""Synthetic forecast experiment with a fixed information set at dispatch."""
from dataclasses import dataclass, replace
from math import sqrt
from random import Random

from .battery import _require_finite
from .degradation import LinearAgingModel
from .dispatch import Tariff
from .profiles import EnergyProfiles


@dataclass(frozen=True)
class Forecast:
    profiles: EnergyProfiles
    tariff: Tariff
    aging: LinearAgingModel = LinearAgingModel()
    temperature_c: float = 25.0

    def __post_init__(self):
        self.aging.validate_temperature(self.temperature_c)
        if len(self.profiles.timestamps) != len(self.tariff.buy):
            raise ValueError("Forecast requires one price per interval.")


@dataclass(frozen=True)
class Uncertainty:
    seed: int = 810
    count: int = 100
    horizon: int = 4
    solar_sigma: float = 0.25
    load_sigma: float = 0.15
    solar_bias: float = 0.0
    load_bias: float = 0.0
    correlation: float = 0.65
    aging_sigma: float = 0.30
    temperature_sigma: float = 3.0
    price_sigma: float = 0.0

    def __post_init__(self):
        for key, low, high in (("seed", 0, 2**31-1), ("count", 1, 300), ("horizon", 1, 96)):
            value = getattr(self, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{key} must be an integer in [{low}, {high}].")
        for key, low, high in (
            ("solar_sigma", 0, 2), ("load_sigma", 0, 2), ("solar_bias", -1, 2), ("load_bias", -1, 2),
            ("correlation", 0, 0.99), ("aging_sigma", 0, 2), ("temperature_sigma", 0, 20),
            ("price_sigma", 0, 2),
        ):
            value = getattr(self, key)
            _require_finite(key, value)
            if not low <= value <= high:
                raise ValueError(f"{key} must be in [{low}, {high}].")


def _series(values, rng, sigma, bias, rho, floor=0):
    """Draw stationary AR(1) Gaussian shocks and apply a nonnegative multiplier."""
    z = rng.gauss(0, 1)
    scale = sqrt(1 - rho*rho)
    output = []
    for value in values:
        output.append(max(floor, value * max(0, 1 + bias + sigma*z)))
        z = rho*z + scale*rng.gauss(0, 1)
    return tuple(output)


def realized_scenarios(forecast, config):
    """Yield independent seeded realizations, followed by separately labeled stresses."""
    p, t, m = forecast.profiles, forecast.tariff, forecast.aging
    if len(p.timestamps) != config.horizon:
        raise ValueError("Forecast horizon must match the prepared profile.")
    rng = Random(config.seed)
    for index in range(config.count):
        realized = replace(p,
            load_kw=_series(p.load_kw, rng, config.load_sigma, config.load_bias, config.correlation),
            solar_kw=_series(p.solar_kw, rng, config.solar_sigma, config.solar_bias, config.correlation))
        prices = replace(t, buy=_series(t.buy, rng, config.price_sigma, 0, config.correlation, t.sell))
        aging = replace(m, calendar_loss_per_year=m.calendar_loss_per_year*max(0, 1+rng.gauss(0, config.aging_sigma)),
                        cycle_loss_per_efc=m.cycle_loss_per_efc*max(0, 1+rng.gauss(0, config.aging_sigma)))
        temperature = max(10, min(40, forecast.temperature_c + rng.gauss(0, config.temperature_sigma)))
        yield f"MC {index+1:03d}", Forecast(realized, prices, aging, temperature)
    dark = replace(p, solar_kw=(0.,)*len(p.timestamps))
    surge = tuple(1.5*x for x in p.load_kw)
    yield "Stress · solar outage", replace(forecast, profiles=dark)
    yield "Stress · load surge", replace(forecast, profiles=replace(p, load_kw=surge))
    yield "Stress · combined", replace(forecast, profiles=replace(dark, load_kw=surge),
        aging=replace(m, cycle_loss_per_efc=2*m.cycle_loss_per_efc), temperature_c=40.0)


def errors(expected, actual):
    """Signed realization-minus-forecast bias, MAE and RMSE in the series' units."""
    if not expected or len(expected) != len(actual):
        raise ValueError("Forecast and actual series must have equal nonzero lengths.")
    residuals = [a-f for f, a in zip(expected, actual)]
    return dict(bias=sum(residuals)/len(residuals),
                mae=sum(abs(x) for x in residuals)/len(residuals),
                rmse=sqrt(sum(x*x for x in residuals)/len(residuals)))
