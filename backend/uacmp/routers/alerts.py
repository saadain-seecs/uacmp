from __future__ import annotations
from datetime import date, datetime
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..db import get_db, utcnow
from ..deps import ApiError, Page, admin, current_user, org_of, staff
from ..models import Alert, AuditLog, UsageRecord, User
from ..services import dashboards as D
from ..services.costs import day_bounds_utc

router = APIRouter(prefix="/api/v1", tags=["Alerts and audit"])


def _out(a: Alert, names: dict) -> dict:
    return {"id": a.id, "kind": a.kind, "scope": a.scope, "threshold": a.threshold, "message": a.message, "context": a.context,
            "user_id": a.user_id, "user_name": names.get(a.user_id), "created_at": a.created_at, "read": a.read_at is not None,
            "email_status": a.email_status, "period_start": a.period_start}


@router.get("/alerts")
def alerts(unread: bool = False, kind: str | None = None, page: Page = Depends(), me: User = Depends(staff), db: Session = Depends(get_db)):
    stmt = select(Alert).where(Alert.org_id == me.org_id).order_by(Alert.created_at.desc())
    if unread: stmt = stmt.where(Alert.read_at.is_(None))
    if kind: stmt = stmt.where(Alert.kind == kind)
    names = {u.id: u.name for u in db.scalars(select(User).where(User.org_id == me.org_id))}
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    unread_n = db.scalar(select(func.count(Alert.id)).where(Alert.org_id == me.org_id, Alert.read_at.is_(None)))
    return {"items": [_out(a, names) for a in db.scalars(stmt.limit(page.size).offset(page.offset))], "total": total, "unread": unread_n}


@router.post("/alerts/{aid}/read")
def read_alert(aid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    a = db.get(Alert, aid)
    if not a or a.org_id != me.org_id: raise ApiError(404, "not_found", "The alert does not exist.")
    a.read_at = a.read_at or utcnow(); db.commit(); return {"id": a.id, "read": True}


@router.post("/alerts/read-all")
def read_all(me: User = Depends(admin), db: Session = Depends(get_db)):
    n = 0
    for a in db.scalars(select(Alert).where(Alert.org_id == me.org_id, Alert.read_at.is_(None))): a.read_at = utcnow(); n += 1
    db.commit(); return {"marked": n}


@router.get("/alerts/{aid}/records")
def alert_records(aid: int, me: User = Depends(staff), db: Session = Depends(get_db)):
    a = db.get(Alert, aid)
    if not a or a.org_id != me.org_id: raise ApiError(404, "not_found", "The alert does not exist.")
    org = org_of(db, me)
    if a.scope == "user_limit" and a.user_id:
        return D.usage_rows(db, org, a.period_start, a.period_start if a.kind == "anomaly" else a.created_at.date(), user_id=a.user_id, status="success", limit=25)
    return D.usage_rows(db, org, a.period_start, a.created_at.date(), status="success", limit=25)


@router.get("/my/alerts")
def my_alerts(me: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = list(db.scalars(select(Alert).where(Alert.user_id == me.id, Alert.scope == "user_limit").order_by(Alert.created_at.desc()).limit(50)))
    for a in rows:
        if a.user_seen_at is None: a.user_seen_at = utcnow()
    db.commit()
    return {"items": [_out(a, {me.id: me.name}) for a in rows]}


@router.get("/my/alerts/count")
def my_alert_count(me: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"unseen": db.scalar(select(func.count(Alert.id)).where(Alert.user_id == me.id, Alert.scope == "user_limit", Alert.user_seen_at.is_(None)))}


@router.get("/audit-log")
def audit_log(action: str | None = None, actor_id: int | None = None, start: date | None = None, end: date | None = None,
              page: Page = Depends(), me: User = Depends(admin), db: Session = Depends(get_db)):
    org = org_of(db, me)
    stmt = select(AuditLog).where(AuditLog.org_id == org.id).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if action: stmt = stmt.where(AuditLog.action.startswith(action))
    if actor_id: stmt = stmt.where(AuditLog.actor_id == actor_id)
    if start: stmt = stmt.where(AuditLog.created_at >= day_bounds_utc(start, org.timezone)[0])
    if end: stmt = stmt.where(AuditLog.created_at < day_bounds_utc(end, org.timezone)[1])
    names = {u.id: u.name for u in db.scalars(select(User).where(User.org_id == org.id))}
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    return {"total": total, "items": [{"id": r.id, "created_at": r.created_at, "actor_id": r.actor_id, "actor_name": names.get(r.actor_id, "System"),
            "action": r.action, "target_type": r.target_type, "target_id": r.target_id, "details": r.details}
            for r in db.scalars(stmt.limit(page.size).offset(page.offset))]}
