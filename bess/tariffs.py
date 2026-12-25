"""Versioned partial MSEDCL tariff with explicit units and currency."""
from datetime import date, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .battery import _require_finite
from .dispatch import Tariff

ORDER = "https://merc.gov.in/wp-content/uploads/2026/03/MSEDCL-Order_75-of-2025_25032026.pdf"
HT_LABEL = "MSEDCL HT I(A) · FY 2026–27 partial import charges"
HT_SCOPE = ("MERC Case 75 of 2025, Table 8 and Annexure II. Ordinary HT supply, excluding EHV. "
            "Energy, seasonal ToD and wheeling only. Excludes monthly demand, taxes, duties, FAC, "
            "other adjustments and export settlement. Constant assumed grid import power factor.")


def kolkata():
    """Use IANA local time, with the same fixed UTC offset for the scoped FY on Windows."""
    try:
        return ZoneInfo("Asia/Kolkata")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")


def msedcl_ht_industry(profiles, *, power_factor, replacement_inr):
    """Compile INR/kWh coefficients from INR/kVAh using S=P/PF.

    Weight intervals that cross a ToD boundary assuming constant import power.
    """
    _require_finite("Power factor", power_factor)
    if not 0 < power_factor <= 1:
        raise ValueError("Power factor must be in (0, 1].")
    zone = kolkata()
    first, end = date(2026, 4, 1), date(2027, 4, 1)
    rates = []
    for utc in profiles.timestamps:
        start = utc.astimezone(zone)
        stop = start + profiles.interval
        if start.date() < first or stop.date() > end or (stop.date() == end and stop.time() != time()):
            raise ValueError("MSEDCL profile must be inside FY 2026–27 in Asia/Kolkata.")
        cursor, cost = start, 0.0
        while cursor < stop:
            midnight = cursor.replace(hour=0, minute=0, second=0, microsecond=0)
            if cursor.hour < 9:
                multiplier, boundary = 1, midnight + timedelta(hours=9)
            elif cursor.hour < 17:
                multiplier = 0.85 if 4 <= cursor.month <= 9 else 0.75
                boundary = midnight + timedelta(hours=17)
            else:
                multiplier, boundary = 1.20, midnight + timedelta(days=1)
            next_time = min(stop, boundary)
            cost += (next_time-cursor).total_seconds() * (8.44*multiplier + 0.81)
            cursor = next_time
        rates.append(cost/profiles.interval.total_seconds()/power_factor)
    return Tariff(tuple(rates), sell=0, demand=0, replacement=replacement_inr, currency="INR")
