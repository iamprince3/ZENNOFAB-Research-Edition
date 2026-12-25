"""Settle interval-average AC energy at a constrained utility meter."""

from dataclasses import dataclass
from math import fsum, isfinite, ulp
from typing import Optional

from .battery import _require_finite


@dataclass(frozen=True)
class GridLimits:
    """Directional AC power caps in kW. None leaves that direction unrestricted."""

    max_import_kw: Optional[float] = None
    max_export_kw: Optional[float] = None

    def __post_init__(self) -> None:
        for name in ("max_import_kw", "max_export_kw"):
            limit = getattr(self, name)
            if limit is not None:
                _require_finite(name, limit)
                if limit < 0:
                    raise ValueError(f"{name} must be nonnegative")

    @classmethod
    def zero_export(cls, max_import_kw: Optional[float] = None) -> "GridLimits":
        """Block utility exports while optionally limiting imports."""
        return cls(max_import_kw=max_import_kw, max_export_kw=0.0)


@dataclass(frozen=True)
class _Exchange:
    imported_kwh: float = 0.0
    exported_kwh: float = 0.0
    curtailed_solar_kwh: float = 0.0
    unserved_load_kwh: float = 0.0
    unserved_battery_charge_kwh: float = 0.0
    unallocated_surplus_kwh: float = 0.0


def _limited_energy(energy: float, limit_kw: Optional[float], hours: float) -> float:
    return energy if limit_kw is None else min(energy, limit_kw * hours)


def _unresolved_energy(required: float, allocated: float) -> float:
    """Treat float rounding near a boundary as an accounting residual."""
    gap = required - allocated
    tolerance = min(4 * ulp(required), 1e-12 * required)
    return gap if gap > tolerance else 0.0


def _settle_exchange(
    limits: GridLimits,
    hours: float,
    load_kwh: float,
    solar_kwh: float,
    charge_kwh: float,
    discharge_kwh: float,
) -> _Exchange:
    """Cap exchange, curtail PV, and report energy the requested schedule cannot place."""
    net_import = fsum((load_kwh, -solar_kwh, charge_kwh, -discharge_kwh))
    if not all(map(isfinite, (load_kwh, solar_kwh, net_import))):
        raise ValueError("site energies must be finite")

    if net_import >= 0:
        imported = _limited_energy(net_import, limits.max_import_kw, hours)
        shortfall = _unresolved_energy(net_import, imported)
        # Give site load priority when the connection cannot also supply charging.
        missing_charge = min(shortfall, charge_kwh)
        return _Exchange(
            imported_kwh=imported,
            unserved_load_kwh=min(load_kwh, shortfall - missing_charge),
            unserved_battery_charge_kwh=missing_charge,
        )

    surplus = -net_import
    exported = _limited_energy(surplus, limits.max_export_kw, hours)
    remaining = surplus - exported
    curtailed = min(remaining, solar_kwh)
    return _Exchange(
        exported_kwh=exported,
        curtailed_solar_kwh=curtailed,
        unallocated_surplus_kwh=_unresolved_energy(remaining, curtailed),
    )
