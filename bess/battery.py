"""A deterministic, single-step battery energy balance at the AC meter."""

from dataclasses import dataclass, field
from math import isfinite, ulp
from typing import Optional


def _require_finite(name: str, value: float) -> None:
    """Check that a value is a finite real number representable as a float."""
    try:
        if not isinstance(value, bool) and isinstance(value, (int, float)) and isfinite(value):
            return
    except OverflowError:
        pass
    raise ValueError(f"{name} must be a finite number")


@dataclass(frozen=True)
class BatterySpec:
    """Fixed model parameters for a run. SOH and efficiencies are fractions."""

    nominal_energy_kwh: float
    max_charge_kw: float
    max_discharge_kw: float
    charge_efficiency: float = 1.0
    discharge_efficiency: float = 1.0
    soh: float = 1.0
    min_soc: float = 0.0
    max_soc: float = 1.0

    def __post_init__(self) -> None:
        for name in ("nominal_energy_kwh", "max_charge_kw", "max_discharge_kw"):
            value = getattr(self, name)
            _require_finite(name, value)
            if value <= 0:
                raise ValueError(f"{name} must be positive")

        for name in ("charge_efficiency", "discharge_efficiency", "soh"):
            value = getattr(self, name)
            _require_finite(name, value)
            if not 0 < value <= 1:
                raise ValueError(f"{name} must be in (0, 1]")

        _require_finite("min_soc", self.min_soc)
        _require_finite("max_soc", self.max_soc)
        if not 0 <= self.min_soc < self.max_soc <= 1:
            raise ValueError("SOC limits must satisfy 0 <= min_soc < max_soc <= 1")
        if self.min_energy_kwh >= self.max_energy_kwh:
            raise ValueError("SOC limits must define a representable energy window")

    @property
    def available_energy_kwh(self) -> float:
        """Full-charge energy capacity at the specified SOH."""
        return float(self.nominal_energy_kwh) * self.soh

    @property
    def min_energy_kwh(self) -> float:
        return self.min_soc * self.available_energy_kwh

    @property
    def max_energy_kwh(self) -> float:
        return self.max_soc * self.available_energy_kwh

    @property
    def operating_window_kwh(self) -> float:
        """Energy between the configured lower and upper SOC limits."""
        return self.max_energy_kwh - self.min_energy_kwh

    def soc_at_energy(self, stored_energy_kwh: float) -> float:
        """Convert a physically valid stored energy to a fraction of available capacity."""
        _require_finite("stored_energy_kwh", stored_energy_kwh)
        if not 0 <= stored_energy_kwh <= self.available_energy_kwh:
            raise ValueError("stored_energy_kwh must be between zero and available capacity")
        return stored_energy_kwh / self.available_energy_kwh

    def _validate_power(self, grid_power_kw: float) -> None:
        _require_finite("grid_power_kw", grid_power_kw)
        if not -self.max_charge_kw <= grid_power_kw <= self.max_discharge_kw:
            raise ValueError("grid_power_kw exceeds the charge or discharge limit")


@dataclass(frozen=True)
class StepResult:
    """Stored energy, ending SOC, and nonnegative metered flows and losses."""

    initial_energy_kwh: float
    final_energy_kwh: float
    soc: float
    grid_import_kwh: float
    grid_export_kwh: float
    loss_kwh: float
    # Legacy manually constructed steps lack the internal transfer ledger.
    battery_charge_kwh: Optional[float] = field(default=None, compare=False)
    battery_discharge_kwh: Optional[float] = field(default=None, compare=False)

    @property
    def balance_residual_kwh(self) -> float:
        """Meter net import minus stored energy change and conversion loss."""
        stored_change = self.final_energy_kwh - self.initial_energy_kwh
        return (self.grid_import_kwh - self.grid_export_kwh) - self.loss_kwh - stored_change


def step(
    spec: BatterySpec,
    initial_energy_kwh: float,
    grid_power_kw: float,
    duration_h: float,
) -> StepResult:
    """Advance one constant-power interval. Positive power exports to the grid.

    Invalid inputs and infeasible power or SOC requests raise ValueError.
    """
    _require_finite("initial_energy_kwh", initial_energy_kwh)
    spec._validate_power(grid_power_kw)
    _require_finite("duration_h", duration_h)
    if duration_h <= 0:
        raise ValueError("duration_h must be positive")
    lower = spec.min_energy_kwh
    upper = spec.max_energy_kwh
    if not lower <= initial_energy_kwh <= upper:
        raise ValueError("initial_energy_kwh is outside the operating SOC window")

    # Split signed AC energy into import and export for an auditable ledger.
    grid_energy = float(grid_power_kw) * duration_h
    _require_finite("grid energy", grid_energy)
    grid_import = max(0.0, -grid_energy)
    grid_export = max(0.0, grid_energy)
    stored_from_charge = grid_import * spec.charge_efficiency
    removed_for_discharge = grid_export / spec.discharge_efficiency
    _require_finite("energy removed for discharge", removed_for_discharge)
    stored_change = stored_from_charge - removed_for_discharge
    final_energy = initial_energy_kwh + stored_change
    _require_finite("final stored energy", final_energy)

    # Allow roundoff at a bound, while rejecting infeasible dispatch.
    tolerance = 4 * ulp(spec.available_energy_kwh)
    if lower - final_energy > tolerance or final_energy - upper > tolerance:
        raise ValueError("requested step would exceed the operating SOC window")
    final_energy = min(upper, max(lower, final_energy))

    losses = (grid_import - stored_from_charge) + (removed_for_discharge - grid_export)
    return StepResult(
        initial_energy_kwh=initial_energy_kwh,
        final_energy_kwh=final_energy,
        soc=spec.soc_at_energy(final_energy),
        grid_import_kwh=grid_import,
        grid_export_kwh=grid_export,
        loss_kwh=losses,
        battery_charge_kwh=stored_from_charge,
        battery_discharge_kwh=removed_for_discharge,
    )
