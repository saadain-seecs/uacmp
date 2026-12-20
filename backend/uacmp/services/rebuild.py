from __future__ import annotations
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from ..models import DailyUsageSummary, Organization, SpendCounter, UsageRecord
from .costs import local_date, period_end_utc, period_start


def rebuild_range(db: Session, org: Organization, start: datetime, end: datetime) -> None:
    """Recompute daily summaries and spend counters for every day/period touched by [start, end)."""
    d0, d1 = local_date(start, org.timezone), local_date(end, org.timezone)
    days = db.scalars(select(DailyUsageSummary).where(DailyUsageSummary.day >= d0, DailyUsageSummary.day <= d1)).all()
    for s in days: db.delete(s)
    db.flush()
    recs = db.scalars(select(UsageRecord).where(UsageRecord.org_id == org.id, UsageRecord.status == "success")).all()
    agg: dict = defaultdict(lambda: [0, 0, 0, Decimal(0)])
    for r in recs:
        d = local_date(r.requested_at, org.timezone)
        if d0 <= d <= d1:
            a = agg[(d, r.user_id, r.model_id)]; a[0] += 1; a[1] += r.input_tokens or 0; a[2] += r.output_tokens or 0; a[3] += Decimal(r.cost)
    for (d, u, m), a in agg.items():
        db.add(DailyUsageSummary(day=d, user_id=u, model_id=m, request_count=a[0], input_tokens=a[1], output_tokens=a[2], cost=a[3]))
    # counters
    touched = {(p, period_start(start, p, org.timezone)) for p in ("day", "week", "month")}
    cur = start
    while cur < end:
        for p in ("day", "week", "month"): touched.add((p, period_start(cur, p, org.timezone)))
        cur = cur.replace(microsecond=0) + __import__("datetime").timedelta(days=1)
    for p in ("day", "week", "month"): touched.add((p, period_start(end, p, org.timezone)))
    totals: dict = defaultdict(Decimal)
    for r in recs:
        for p, st in touched:
            if period_start(r.requested_at, p, org.timezone) == st and p == p:
                totals[("user", r.user_id, p, st)] += Decimal(r.cost)
                if p == "month": totals[("org", org.id, p, st)] += Decimal(r.cost)
    for (scope, owner, p, st) in {k for k in totals}:
        row = db.get(SpendCounter, (scope, owner, p, st))
        if row is None: db.add(SpendCounter(scope=scope, owner_id=owner, period=p, period_start=st, spent=totals[(scope, owner, p, st)]))
        else: row.spent = totals[(scope, owner, p, st)]
    for row in db.scalars(select(SpendCounter)):   # counters with no remaining spend in a touched period
        if (row.period, row.period_start) in touched and (row.scope, row.owner_id, row.period, row.period_start) not in totals:
            row.spent = Decimal(0)
