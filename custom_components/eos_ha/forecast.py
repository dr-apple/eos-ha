"""Pure builders for the hourly forecast series that the sync pushes into EOS.

No Home Assistant imports, so they can be tested on their own.

- Solcast: sums the hourly "detailedHourly" lists (kWh per hour, which is kW on
  average) into watts per hour.
- §14a tariff: the hourly price from the working-price helper plus the grid fee
  tier that applies at that hour. Winter (Oct–Mar) has HT 18–22 h and NT 0–6 h,
  otherwise ST. Same rule as the template helper "Aktueller Strompreis §14a".
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .parse import parse_time

WINTER_MONTHS = frozenset({1, 2, 3, 10, 11, 12})


def floor_to_hour(moment: datetime) -> datetime:
    return moment.replace(minute=0, second=0, microsecond=0)


def solcast_watts(
    hourly_lists: list[list[dict[str, Any]]], start: datetime, hours: int
) -> list[float]:
    """Watts per hour from Solcast, starting at `start`, stopping at the first gap.

    `hourly_lists` are Solcast detailedHourly attributes (today, tomorrow).
    Overlapping hours take the value from the later list. A gap ends the series,
    so the result is never padded with zeros.
    """
    by_hour: dict[datetime, float] = {}
    for hourly in hourly_lists:
        for entry in hourly or []:
            raw = entry.get("period_start")
            when = raw if isinstance(raw, datetime) else parse_time(raw)
            value = entry.get("pv_estimate")
            if when is None or not isinstance(value, (int, float)):
                continue
            by_hour[floor_to_hour(when)] = float(value) * 1000.0

    watts: list[float] = []
    for i in range(hours):
        key = start + timedelta(hours=i)
        if key not in by_hour:
            break
        watts.append(round(by_hour[key], 1))
    return watts


def is_winter(moment: datetime) -> bool:
    return moment.month in WINTER_MONTHS


def grid_fee_tier(moment: datetime, nne_ht: float, nne_st: float, nne_nt: float) -> float:
    """Grid fee in €/kWh that applies at this local hour."""
    if is_winter(moment) and 18 <= moment.hour < 22:
        return nne_ht
    if is_winter(moment) and 0 <= moment.hour < 6:
        return nne_nt
    return nne_st


def tariff_eur_per_wh(
    start: datetime,
    hours: int,
    base_price_eur_kwh: float,
    nne_ht: float,
    nne_st: float,
    nne_nt: float,
) -> list[float]:
    """Hourly price in €/Wh for EOS.

    The working-price helper already contains the HT grid fee (nne_ht). It is
    replaced by the fee of the tier that applies at each hour.
    """
    values: list[float] = []
    for i in range(hours):
        moment = start + timedelta(hours=i)
        price_kwh = base_price_eur_kwh - nne_ht + grid_fee_tier(moment, nne_ht, nne_st, nne_nt)
        values.append(round(price_kwh / 1000.0, 9))
    return values
