from __future__ import annotations
from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import Page, current_user, org_of, staff
from ..models import GatewayKey, User
from ..services import dashboards as D
from ..services.limits import usage_status

router = APIRouter(prefix="/api/v1", tags=["Dashboards and usage"])


def _f(start: date | None = Query(None), end: date | None = Query(None), user_id: int | None = None,
       team_id: int | None = None, provider: str | None = None, model_id: int | None = None):
    return dict(start=start, end=end, user_id=user_id, team_id=team_id, provider=provider, model_id=model_id)


def _split(f):
    return f["start"], f["end"], {k: v for k, v in f.items() if k not in ("start", "end")}


@router.get("/dashboard/summary")
def summary(f=Depends(_f), me: User = Depends(staff), db: Session = Depends(get_db)):
    s, e, rest = _split(f); return D.summary(db, org_of(db, me), s, e, **rest)


@router.get("/dashboard/by-{dim}")
def by(dim: str, f=Depends(_f), me: User = Depends(staff), db: Session = Depends(get_db)):
    from ..deps import ApiError
    if dim not in ("provider", "model", "user", "team"): raise ApiError(404, "not_found", "Unknown breakdown.")
    s, e, rest = _split(f); return {"items": D.breakdown(db, org_of(db, me), dim, s, e, **rest)}


@router.get("/dashboard/timeseries")
def ts(group: str = "provider", f=Depends(_f), me: User = Depends(staff), db: Session = Depends(get_db)):
    s, e, rest = _split(f); return D.timeseries(db, org_of(db, me), s, e, group, **rest)


@router.get("/dashboard/top")
def top(f=Depends(_f), me: User = Depends(staff), db: Session = Depends(get_db)):
    s, e, rest = _split(f); return D.top(db, org_of(db, me), s, e, **rest)


@router.get("/dashboard/projection")
def projection(me: User = Depends(staff), db: Session = Depends(get_db)):
    return D.runway(db, org_of(db, me))


@router.get("/usage")
def usage(start: date | None = None, end: date | None = None, user_id: int | None = None, team_id: int | None = None,
          provider: str | None = None, model_id: int | None = None, status: str | None = None, project_tag: str | None = None,
          page: Page = Depends(), me: User = Depends(staff), db: Session = Depends(get_db)):
    org = org_of(db, me); s, e = D._rng(org, start, end)
    return D.usage_rows(db, org, s, e, user_id, provider, model_id, status, project_tag, team_id, page.size, page.offset)


# ---- member views: always scoped to the signed-in user (NFR-SEC-04)
@router.get("/my/dashboard")
def my_dashboard(start: date | None = None, end: date | None = None, me: User = Depends(current_user), db: Session = Depends(get_db)):
    org = org_of(db, me); f = {"user_id": me.id}
    return {"summary": D.summary(db, org, start, end, **f), "by_model": D.breakdown(db, org, "model", start, end, **f),
            "by_provider": D.breakdown(db, org, "provider", start, end, **f),
            "timeseries": D.timeseries(db, org, start, end, "model", **f), "status": usage_status(db, me, org)}


@router.get("/my/usage")
def my_usage(start: date | None = None, end: date | None = None, provider: str | None = None, model_id: int | None = None,
             status: str | None = None, project_tag: str | None = None, page: Page = Depends(),
             me: User = Depends(current_user), db: Session = Depends(get_db)):
    org = org_of(db, me); s, e = D._rng(org, start, end)
    return D.usage_rows(db, org, s, e, me.id, provider, model_id, status, project_tag, None, page.size, page.offset)
