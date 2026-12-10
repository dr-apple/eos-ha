"""Pure tests for the Solcast and §14a series builders."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.eos_ha.forecast import (  # noqa: E402
    grid_fee_tier,
    solcast_watts,
    tariff_eur_per_wh,
)

BERLIN = timezone(timedelta(hours=1))


def _hourly(start: datetime, values: list[float]) -> list[dict]:
    return [
        {"period_start": (start + timedelta(hours=i)).isoformat(), "pv_estimate": v}
        for i, v in enumerate(values)
    ]


def test_solcast_kwh_per_hour_becomes_watts():
    start = datetime(2026, 12, 10, 8, tzinfo=BERLIN)
    today = _hourly(start, [0.5, 1.25])
    assert solcast_watts([today], start, 2) == [500.0, 1250.0]


def test_solcast_stops_at_first_gap_and_never_pads_with_zero():
    start = datetime(2026, 12, 10, 22, tzinfo=BERLIN)
    today = _hourly(start, [0.1, 0.2])  # 22:00 and 23:00 only
    assert solcast_watts([today], start, 24) == [100.0, 200.0]


def test_solcast_joins_today_and_tomorrow():
    start = datetime(2026, 12, 10, 23, tzinfo=BERLIN)
    today = _hourly(datetime(2026, 12, 10, 22, tzinfo=BERLIN), [0.3, 0.4])
    tomorrow = _hourly(datetime(2026, 12, 11, 0, tzinfo=BERLIN), [0.5, 0.6])
    assert solcast_watts([today, tomorrow], start, 3) == [400.0, 500.0, 600.0]


def test_solcast_ignores_broken_entries():
    start = datetime(2026, 12, 10, 8, tzinfo=BERLIN)
    rows = [
        {"period_start": "not a date", "pv_estimate": 1},
        {"period_start": start.isoformat(), "pv_estimate": None},
        {"period_start": start.isoformat(), "pv_estimate": 0.7},
    ]
    assert solcast_watts([rows], start, 1) == [700.0]


def test_winter_tiers_follow_the_template_rule():
    winter = datetime(2026, 12, 10, 0, tzinfo=BERLIN)
    assert grid_fee_tier(winter.replace(hour=3), 0.0878, 0.0670, 0.0182) == 0.0182
    assert grid_fee_tier(winter.replace(hour=19), 0.0878, 0.0670, 0.0182) == 0.0878
    assert grid_fee_tier(winter.replace(hour=12), 0.0878, 0.0670, 0.0182) == 0.0670


def test_summer_is_always_standard_tier():
    summer = datetime(2026, 7, 10, 19, tzinfo=BERLIN)
    assert grid_fee_tier(summer, 0.0878, 0.0670, 0.0182) == 0.0670


def test_tariff_matches_template_values_for_247_ct_base():
    start = datetime(2026, 12, 10, 16, tzinfo=BERLIN)
    values = tariff_eur_per_wh(start, 24, 0.247, 0.0878, 0.0670, 0.0182)
    # 16:00 ST -> 0.2262 €/kWh (the HA helper rounds this to 0.226), 19:00 HT -> 0.247, 03:00 NT -> 0.1774
    assert round(values[0] * 1000, 4) == 0.2262
    assert round(values[3] * 1000, 4) == 0.247
    assert round(values[11] * 1000, 4) == 0.1774
    assert len(values) == 24


def test_solcast_accepts_datetime_objects_as_delivered_by_ha():
    # The real Solcast sensor attribute holds datetime objects, not strings.
    start = datetime(2026, 12, 10, 8, tzinfo=BERLIN)
    rows = [{"period_start": start, "pv_estimate": 0.5}]
    assert solcast_watts([rows], start, 1) == [500.0]
