"""Input validation for regularly sampled average AC power profiles."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Sequence

from .battery import _require_finite


def _power_values(
    name: str, values: Sequence[float], count: int, *, allow_negative: bool = False
) -> tuple[float, ...]:
    """Copy and validate one power value per interval."""
    try:
        powers = tuple(values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence of kW values") from exc
    if len(powers) != count:
        raise ValueError(f"{name} must have {count} values (one per timestamp)")
    for index, power in enumerate(powers):
        label = f"{name}[{index}]"
        _require_finite(label, power)
        if not allow_negative and power < 0:
            raise ValueError(f"{label} must be nonnegative")
    return tuple(float(power) for power in powers)


@dataclass(frozen=True)
class EnergyProfiles:
    """Aligned AC load and solar powers, with UTC timestamps at interval starts."""

    timestamps: Sequence[datetime]
    interval: timedelta
    load_kw: Sequence[float]
    solar_kw: Sequence[float]
    power_unit: str = "kW"

    def __post_init__(self) -> None:
        if self.power_unit != "kW":
            raise ValueError("power_unit must be 'kW'; convert inputs before simulation")
        if not isinstance(self.interval, timedelta) or self.interval <= timedelta(0):
            raise ValueError("interval must be a positive timedelta")
        try:
            timestamps = tuple(self.timestamps)
        except TypeError as exc:
            raise ValueError("timestamps must be a sequence of UTC datetimes") from exc
        if not timestamps:
            raise ValueError("timestamps must contain at least one interval start")
        for index, timestamp in enumerate(timestamps):
            if not isinstance(timestamp, datetime) or timestamp.utcoffset() != timedelta(0):
                raise ValueError(f"timestamps[{index}] must be a timezone-aware UTC datetime")
            if index and abs((timestamp - timestamps[index - 1] - self.interval).total_seconds()) > 1e-3:
                raise ValueError(
                    f"timestamps[{index}] must follow the previous timestamp by exactly interval"
                )
        try:
            timestamps[-1] + self.interval
        except OverflowError as exc:
            raise ValueError("the final interval end is outside the datetime range") from exc
        object.__setattr__(self, "timestamps", timestamps)
        for name in ("load_kw", "solar_kw"):
            powers = _power_values(name, getattr(self, name), len(timestamps))
            object.__setattr__(self, name, powers)
