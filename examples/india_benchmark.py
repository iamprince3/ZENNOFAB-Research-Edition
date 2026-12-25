"""Equivalent INR-only decision studies. Historical USD scripts stay reproducible."""
from dataclasses import replace

from bess.finance import synthetic_prices
from bess.reliability import AdaptiveSettings
from bess.risk_experiment import CUSTOM,MSEDCL
from examples.uncertainty_benchmark import benchmark


def india_config(count=100, *, regulated=False):
    source = benchmark(count)
    rates = synthetic_prices("INR")
    return replace(source,tariff_kind=MSEDCL if regulated else CUSTOM[1],off_peak=rates.off_peak,
                   peak=rates.peak,export=rates.export,demand=rates.demand,replacement=rates.replacement)


INDIA_ADAPTIVE = AdaptiveSettings(cost_overrun=300)
