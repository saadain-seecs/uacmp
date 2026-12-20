from __future__ import annotations
import secrets
from sqlalchemy import func, select
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from ..db import get_db, utcnow
from ..deps import ApiError, admin, org_of, user_out
from ..models import PlanAssignment, Plan, SpendCounter, Team, User
from ..schemas import TeamIn, UserCreate, UserPatch
from ..security import hash_password
from ..services import audit
from ..services.costs import period_start

router = APIRouter(prefix="/api/v1", tags=["Users and teams"])


def _temp_password() -> str:
    return secrets.token_urlsafe(9) + "aA1!"


@router.get("/users")
def list_users(q: str | None = None, role: str | None = None, status: str | None = None,
               team_id: int | None = None, me: User = Depends(admin), db: Session = Depends(get_db)):
    org = org_of(db, me)
    stmt = select(User).where(User.org_id == org.id).order_by(User.name)
    if q: stmt = stmt.where(func.lower(User.name).contains(q.lower()) | func.lower(User.email).contains(q.lower()))
    if role: stmt = stmt.where(User.role == role)
    if status: stmt = stmt.where(User.status == status)
    if team_id: stmt = stmt.where(User.team_id == team_id)
    users = list(db.scalars(stmt))
    start = period_start(utcnow(), "month", org.timezone)
    spend = {c.owner_id: c.spent for c in db.scalars(select(SpendCounter).where(
        SpendCounter.scope == "user", SpendCounter.period == "month", SpendCounter.period_start == start))}
    plans = {p.id: p for p in db.scalars(select(Plan).where(Plan.org_id == org.id))}
    by_user = {a.user_id: plans[a.plan_id].name for a in db.scalars(select(PlanAssignment)) if a.user_id}
    by_team = {a.team_id: plans[a.plan_id].name for a in db.scalars(select(PlanAssignment)) if a.team_id}
    out = []
    for u in users:
        d = user_out(u); d["month_spend"] = spend.get(u.id, 0)
        d["plan_name"] = by_user.get(u.id) or by_team.get(u.team_id)
        out.append(d)
    return {"items": out, "total": len(out)}


@router.post("/users", status_code=201)
def create_user(body: UserCreate, me: User = Depends(admin), db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise ApiError(409, "conflict", "A user with this email already exists.")
    if body.team_id and not db.get(Team, body.team_id): raise ApiError(422, "validation_error", "Team not found.")
    pw = body.password or _temp_password()
    u = User(org_id=me.org_id, name=body.name.strip(), email=email, role=body.role, team_id=body.team_id, password_hash=hash_password(pw))
    db.add(u); db.flush()
    audit.add(db, me.org_id, me.id, "user.create", "user", u.id, {"email": email, "role": body.role})
    db.commit(); db.refresh(u)
    return {**user_out(u), "temporary_password": None if body.password else pw}


@router.patch("/users/{uid}")
def patch_user(uid: int, body: UserPatch, me: User = Depends(admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.org_id != me.org_id: raise ApiError(404, "not_found", "The user does not exist.")
    changes = {}
    if body.name: changes["name"] = [u.name, body.name]; u.name = body.name.strip()
    if body.role and body.role != u.role:
        if u.role == "administrator" and db.scalar(select(func.count()).select_from(User).where(
                User.org_id == me.org_id, User.role == "administrator", User.status == "active")) <= 1:
            raise ApiError(409, "conflict", "At least one active administrator is required.")
        changes["role"] = [u.role, body.role]; u.role = body.role
    if body.clear_team: changes["team_id"] = [u.team_id, None]; u.team_id = None
    elif body.team_id is not None:
        if not db.get(Team, body.team_id): raise ApiError(422, "validation_error", "Team not found.")
        changes["team_id"] = [u.team_id, body.team_id]; u.team_id = body.team_id
    audit.add(db, me.org_id, me.id, "user.update", "user", u.id, changes)
    db.commit(); db.refresh(u)
    return user_out(u)


@router.post("/users/{uid}/deactivate")
def deactivate(uid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.org_id != me.org_id: raise ApiError(404, "not_found", "The user does not exist.")
    if u.id == me.id: raise ApiError(409, "conflict", "You cannot deactivate your own account.")
    u.status = "deactivated"      # login and gateway keys stop working at once; history stays (FR-USR-03)
    audit.add(db, me.org_id, me.id, "user.deactivate", "user", u.id, {"email": u.email})
    db.commit(); db.refresh(u)
    return user_out(u)


@router.post("/users/{uid}/reactivate")
def reactivate(uid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.org_id != me.org_id: raise ApiError(404, "not_found", "The user does not exist.")
    u.status = "active"; u.failed_attempts = 0; u.locked_until = None
    audit.add(db, me.org_id, me.id, "user.reactivate", "user", u.id, {"email": u.email})
    db.commit(); db.refresh(u)
    return user_out(u)


@router.post("/users/{uid}/reset-password")
def admin_reset_password(uid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.org_id != me.org_id: raise ApiError(404, "not_found", "The user does not exist.")
    pw = _temp_password(); u.password_hash = hash_password(pw); u.failed_attempts = 0; u.locked_until = None
    audit.add(db, me.org_id, me.id, "user.password_reset", "user", u.id, None)
    db.commit()
    return {"temporary_password": pw}


@router.get("/teams")
def list_teams(me: User = Depends(admin), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(User.team_id, func.count()).where(User.org_id == me.org_id, User.team_id.is_not(None)).group_by(User.team_id)).all())
    return {"items": [{"id": t.id, "name": t.name, "member_count": counts.get(t.id, 0)}
                      for t in db.scalars(select(Team).where(Team.org_id == me.org_id).order_by(Team.name))]}


@router.post("/teams", status_code=201)
def create_team(body: TeamIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    if db.scalar(select(Team.id).where(Team.org_id == me.org_id, Team.name == body.name.strip())):
        raise ApiError(409, "conflict", "A team with this name already exists.")
    t = Team(org_id=me.org_id, name=body.name.strip()); db.add(t); db.flush()
    audit.add(db, me.org_id, me.id, "team.create", "team", t.id, {"name": t.name}); db.commit()
    return {"id": t.id, "name": t.name, "member_count": 0}


@router.patch("/teams/{tid}")
def rename_team(tid: int, body: TeamIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    t = db.get(Team, tid)
    if not t or t.org_id != me.org_id: raise ApiError(404, "not_found", "The team does not exist.")
    audit.add(db, me.org_id, me.id, "team.update", "team", t.id, {"name": [t.name, body.name]})
    t.name = body.name.strip(); db.commit()
    return {"id": t.id, "name": t.name}
