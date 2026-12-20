from __future__ import annotations
import threading
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import ModelPrice

_Q = Decimal("0.00000001")


def local_date(dt: datetime, tz: str) -> date:
    return dt.astimezone(ZoneInfo(tz)).date()


def period_start(dt: datetime, period: str, tz: str) -> date:
    """Start of the day, week (Monday) or month that contains dt, in the organisation time zone (SDS 4.5.4)."""
    d = local_date(dt, tz)
    if period == "day": return d
    if period == "week": return d - timedelta(days=d.weekday())
    if period == "month": return d.replace(day=1)
    raise ValueError(period)


def period_end_utc(start: date, period: str, tz: str) -> datetime:
    z = ZoneInfo(tz)
    if period == "day": nxt = start + timedelta(days=1)
    elif period == "week": nxt = start + timedelta(days=7)
    else: nxt = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return datetime(nxt.year, nxt.month, nxt.day, tzinfo=z).astimezone(timezone.utc)


def day_bounds_utc(d: date, tz: str) -> tuple[datetime, datetime]:
    z = ZoneInfo(tz)
    s = datetime(d.year, d.month, d.day, tzinfo=z)
    n = d + timedelta(days=1)
    e = datetime(n.year, n.month, n.day, tzinfo=z)
    return s.astimezone(timezone.utc), e.astimezone(timezone.utc)


def compute_cost(input_tokens: int, output_tokens: int, price) -> Decimal:
    """(input x input price + output x output price) / unit, in exact decimals (FR-PRC-01, 02)."""
    c = (Decimal(input_tokens) * Decimal(price.input_price) + Decimal(output_tokens) * Decimal(price.output_price)) / Decimal(price.unit_tokens)
    return c.quantize(_Q, rounding=ROUND_HALF_UP)


class _PriceCache:
    def __init__(self): self._d: dict[int, list] = {}; self._lock = threading.Lock()

    def get(self, db: Session, model_id: int, at: datetime):
        with self._lock:
            rows = self._d.get(model_id)
        if rows is None:
            rows = list(db.scalars(select(ModelPrice).where(ModelPrice.model_id == model_id)
                                   .order_by(ModelPrice.effective_from.desc())))
            with self._lock: self._d[model_id] = rows
        for p in rows:   # newest first: the first price already in force wins (FR-PRV-04)
            if p.effective_from <= at: return p
        return None

    def clear(self, model_id: int | None = None):
        with self._lock:
            if model_id is None: self._d.clear()
            else: self._d.pop(model_id, None)


prices = _PriceCache()


def price_for(db: Session, model_id: int, at: datetime):
    return prices.get(db, model_id, at)


def money(amount, currency: str) -> str:
    return f"{Decimal(amount):,.2f} {currency}"
