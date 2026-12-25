"""Deterministic, illustrative profiles with no measured or external inputs."""

from datetime import datetime, timedelta, timezone

from .profiles import EnergyProfiles


def synthetic_day(interval_minutes: int = 60) -> tuple[EnergyProfiles, tuple[float, ...]]:
    """Return 24 hours of synthetic site profiles and fixed within-hour power."""
    if type(interval_minutes) is not int or interval_minutes not in (15, 60):
        raise ValueError("synthetic day interval_minutes must be 15 or 60")
    start = datetime(2026, 12, 4, tzinfo=timezone.utc)
    interval = timedelta(minutes=interval_minutes)
    repeats = 60 // interval_minutes
    # Four six-hour blocks approximate changes in industrial activity.
    load = (40,) * 6 + (60,) * 6 + (70,) * 6 + (50,) * 6
    # Illustrative AC PV output with a midday surplus.
    solar = (0,) * 8 + (20,) * 2 + (80,) * 4 + (40,) * 2 + (20,) * 2 + (0,) * 6
    active_dispatch = {12: -10.0, 18: 7.2}
    schedule = tuple(active_dispatch.get(index, 0.0) for index in range(24) for _ in range(repeats))
    profiles = EnergyProfiles(
        tuple(start + index * interval for index in range(24 * repeats)), interval,
        tuple(power for power in load for _ in range(repeats)),
        tuple(power for power in solar for _ in range(repeats)),
    )
    return profiles, schedule
