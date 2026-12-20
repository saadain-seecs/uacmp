from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace as NS
from uacmp.services.costs import compute_cost, period_start, day_bounds_utc


def test_worked_example_from_the_sds():
    # 412 input and 96 output tokens at 0.15 / 0.60 per million (SDS worked example)
    p = NS(input_price=Decimal("0.15"), output_price=Decimal("0.60"), unit_tokens=1_000_000)
    assert compute_cost(412, 96, p) == Decimal("0.00011940")


def test_cost_is_exact_decimal_and_zero_tokens():
    p = NS(input_price=Decimal("2.50"), output_price=Decimal("10"), unit_tokens=1_000_000)
    assert compute_cost(0, 0, p) == Decimal(0)
    assert compute_cost(1_000_000, 1_000_000, p) == Decimal("12.5")
    assert compute_cost(3, 0, p) == Decimal("0.00000750")


def test_period_boundaries_use_the_org_timezone_and_weeks_start_monday():
    t = datetime(2026, 12, 13, 20, 30, tzinfo=timezone.utc)      # 01:30 on Mon 14 Dec in Karachi
    assert period_start(t, "day", "Asia/Karachi") == date(2026, 12, 14)
    assert period_start(t, "week", "Asia/Karachi") == date(2026, 12, 14)
    assert period_start(t, "week", "UTC") == date(2026, 12, 7)
    assert period_start(t, "month", "UTC") == date(2026, 12, 1)
    s, e = day_bounds_utc(date(2026, 12, 14), "Asia/Karachi")
    assert s == datetime(2026, 12, 13, 19, 0, tzinfo=timezone.utc) and (e - s).days == 1
