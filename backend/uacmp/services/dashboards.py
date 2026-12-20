from __future__ import annotations
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..db import utcnow
from ..models import DailyUsageSummary as S, Model, Organization, Team, UsageRecord, User
from .costs import local_date, period_start

ZERO = Decimal(0)


def _rng(org: Organization, start: date | None, end: date | None, default_days: int = 30) -> tuple[date, date]:
    today = local_date(utcnow(), org.timezone)
    end = end or today
    start = start or end - timedelta(days=default_days - 1)
    if start > end: start, end = end, start
    return start, end


def _filters(stmt, start, end, org_id, user_id=None, team_id=None, provider=None, model_id=None, user_ids=None):
    stmt = stmt.join(User, User.id == S.user_id).join(Model, Model.id == S.model_id).where(
        User.org_id == org_id, S.day >= start, S.day <= end)
    if user_id: stmt = stmt.where(S.user_id == user_id)
    if user_ids is not None: stmt = stmt.where(S.user_id.in_(user_ids))
    if team_id: stmt = stmt.where(User.team_id == team_id)
    if provider: stmt = stmt.where(Model.provider == provider)
    if model_id: stmt = stmt.where(S.model_id == model_id)
    return stmt


def _tot(db, org, start, end, **f) -> dict:
    row = db.execute(_filters(select(func.coalesce(func.sum(S.cost), 0), func.coalesce(func.sum(S.request_count), 0),
                                    func.coalesce(func.sum(S.input_tokens), 0), func.coalesce(func.sum(S.output_tokens), 0)),
                              start, end, org.id, **f)).one()
    return {"cost": Decimal(row[0]), "requests": int(row[1]), "input_tokens": int(row[2]), "output_tokens": int(row[3])}


def summary(db: Session, org: Organization, start=None, end=None, **f) -> dict:
    start, end = _rng(org, start, end); span = (end - start).days + 1
    cur = _tot(db, org, start, end, **f)
    prev = _tot(db, org, start - timedelta(days=span), start - timedelta(days=1), **f)
    delta = None if prev["cost"] == 0 else float((cur["cost"] - prev["cost"]) / prev["cost"] * 100)
    users = db.scalar(_filters(select(func.count(func.distinct(S.user_id))), start, end, org.id, **f)) or 0
    return {"range": {"start": start, "end": end, "days": span}, "currency": org.currency, **cur,
            "previous_cost": prev["cost"], "change_percent": delta, "active_users": users,
            "avg_cost_per_request": (cur["cost"] / cur["requests"]) if cur["requests"] else ZERO}


def breakdown(db: Session, org: Organization, by: str, start=None, end=None, **f) -> list[dict]:
    start, end = _rng(org, start, end)
    col = {"provider": Model.provider, "model": Model.model_name, "user": User.name, "team": func.coalesce(Team.name, "No team")}[by]
    stmt = select(col, func.sum(S.cost), func.sum(S.request_count), func.sum(S.input_tokens), func.sum(S.output_tokens))
    if by == "model": stmt = stmt.add_columns(Model.provider)
    if by == "user": stmt = stmt.add_columns(User.id)
    stmt = _filters(stmt, start, end, org.id, **f)
    if by == "team": stmt = stmt.outerjoin(Team, Team.id == User.team_id)
    group = [col] + ([Model.provider] if by == "model" else [User.id] if by == "user" else [])
    rows = db.execute(stmt.group_by(*group).order_by(func.sum(S.cost).desc())).all()
    total = sum((Decimal(r[1]) for r in rows), ZERO)
    out = []
    for r in rows:
        d = {"name": r[0], "cost": Decimal(r[1]), "requests": int(r[2]), "input_tokens": int(r[3]), "output_tokens": int(r[4]),
             "share": float(Decimal(r[1]) / total * 100) if total else 0.0}
        if by == "model": d["provider"] = r[5]
        if by == "user": d["user_id"] = r[5]
        out.append(d)
    return out


def timeseries(db: Session, org: Organization, start=None, end=None, group: str = "provider", **f) -> dict:
    start, end = _rng(org, start, end)
    key = Model.provider if group == "provider" else Model.model_name
    rows = db.execute(_filters(select(S.day, key, func.sum(S.cost), func.sum(S.request_count)), start, end, org.id, **f)
                      .group_by(S.day, key)).all()
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    series: dict[str, dict[date, Decimal]] = defaultdict(dict); req: dict[date, int] = defaultdict(int)
    for d, k, c, n in rows: series[k][d] = Decimal(c); req[d] += int(n)
    return {"days": days, "series": {k: [v.get(d, ZERO) for d in days] for k, v in series.items()},
            "total": [sum((v.get(d, ZERO) for v in series.values()), ZERO) for d in days],
            "requests": [req.get(d, 0) for d in days]}


def runway(db: Session, org: Organization) -> dict:
    """Month-to-date burn and an end-of-month projection from the average of the last 7 days (FR-DASH-05)."""
    today = local_date(utcnow(), org.timezone); first = today.replace(day=1)
    dim = monthrange(today.year, today.month)[1]
    ts = timeseries(db, org, first, today)
    spent = sum(ts["total"], ZERO)
    recent = ts["total"][-7:] if len(ts["total"]) >= 7 else ts["total"]
    if len(ts["total"]) < 7:   # early in the month: borrow from the previous month so the pace isn't noise
        prev = timeseries(db, org, today - timedelta(days=6), today)["total"]; recent = prev
    pace = sum(recent, ZERO) / Decimal(max(1, len(recent)))
    left = dim - today.day
    projected = spent + pace * left
    budget = org.monthly_budget
    return {"currency": org.currency, "month_start": first, "today": today, "days_in_month": dim, "days": ts["days"],
            "daily": ts["total"], "spent": spent, "pace_per_day": pace, "projected": projected, "budget": budget,
            "budget_action": org.budget_action,
            "projected_over_budget": bool(budget is not None and projected > budget),
            "budget_used_percent": float(spent / budget * 100) if budget else None,
            "budget_exhausted_on": (today + timedelta(days=int((budget - spent) / pace)) if budget and pace > 0 and spent < budget else None)}


def top(db: Session, org: Organization, start=None, end=None, n: int = 5, **f) -> dict:
    return {"users": breakdown(db, org, "user", start, end, **f)[:n], "models": breakdown(db, org, "model", start, end, **f)[:n]}


def usage_rows(db: Session, org: Organization, start: date, end: date, user_id=None, provider=None, model_id=None,
               status=None, project_tag=None, team_id=None, limit=50, offset=0, source=None) -> dict:
    from .costs import day_bounds_utc
    s, _ = day_bounds_utc(start, org.timezone); _, e = day_bounds_utc(end, org.timezone)
    base = (select(UsageRecord, User.name, Model.provider, Model.model_name)
            .join(User, User.id == UsageRecord.user_id).outerjoin(Model, Model.id == UsageRecord.model_id)
            .where(UsageRecord.org_id == org.id, UsageRecord.requested_at >= s, UsageRecord.requested_at < e))
    if user_id: base = base.where(UsageRecord.user_id == user_id)
    if team_id: base = base.where(User.team_id == team_id)
    if provider: base = base.where(Model.provider == provider)
    if model_id: base = base.where(UsageRecord.model_id == model_id)
    if status: base = base.where(UsageRecord.status == status)
    if project_tag: base = base.where(UsageRecord.project_tag == project_tag)
    if source: base = base.where(UsageRecord.source == source)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    agg = db.execute(select(func.coalesce(func.sum(base.subquery().c.cost), 0))).scalar() if False else None
    rows = db.execute(base.order_by(UsageRecord.requested_at.desc()).limit(limit).offset(offset)).all()
    items = [{"id": r.id, "request_id": r.request_id, "requested_at": r.requested_at, "user_id": r.user_id, "user_name": un,
              "provider": pv, "model": mn, "status": r.status, "error_code": r.error_code, "input_tokens": r.input_tokens,
              "output_tokens": r.output_tokens, "cost": r.cost, "latency_ms": r.latency_ms, "is_estimated": r.is_estimated,
              "project_tag": r.project_tag, "source": r.source} for r, un, pv, mn in rows]
    return {"items": items, "total": total}
