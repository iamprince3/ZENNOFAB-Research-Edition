"""Presentation and independent hypothetical tariff presets. No currency conversion."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Prices:
    off_peak: float
    peak: float
    export: float
    demand: float
    replacement: float


def synthetic_prices(currency):
    if currency == "INR":
        return Prices(7.0,12.0,2.0,35.0,18_000.0)
    if currency == "USD":
        return Prices(.10,.50,.04,.50,200.)
    raise ValueError("Choose INR or USD.")


def money(value, currency="INR", *, compact=False, places=2):
    """Keep the numeric amount intact and format using the selected currency."""
    if currency not in ("INR","USD"):
        raise ValueError("Choose INR or USD.")
    if value is None:
        return "Unavailable"
    if not isfinite(value):
        raise ValueError("Currency amount must be finite.")
    if currency=="USD":
        return f"${value:,.{places}f}"
    sign = "−" if value<0 else ""
    value = abs(value)
    if compact and value>=1e7:
        return f"{sign}₹{value/1e7:.{places}f} crore"
    if compact and value>=1e5:
        return f"{sign}₹{value/1e5:.{places}f} lakh"
    whole, _, fraction = f"{value:.{places}f}".partition(".")
    tail, left = whole[-3:], whole[:-3]
    groups = []
    while left:
        groups.append(left[-2:])
        left = left[:-2]
    integer = ",".join([*reversed(groups),tail])
    return f"{sign}₹{integer}"+(f".{fraction}" if places else "")
