"""Public entry points for the BESS energy model."""

from .battery import BatterySpec, StepResult, step
from .grid import GridLimits
from .metrics import (
    BatteryMetrics, IntervalRates, PerformanceReport, PeriodMetrics,
    analyze, depth_of_discharge, nominal_energy_rates,
)
from .profiles import EnergyProfiles
from .simulation import ConstraintViolation, EnergyTotals, IntervalResult, SimulationResult, simulate

__all__ = [
    "BatteryMetrics", "BatterySpec", "ConstraintViolation", "EnergyProfiles", "EnergyTotals",
    "GridLimits", "IntervalRates",
    "IntervalResult", "PerformanceReport", "PeriodMetrics", "SimulationResult", "StepResult",
    "analyze", "depth_of_discharge", "nominal_energy_rates", "simulate", "step",
]
