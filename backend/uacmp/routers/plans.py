from __future__ import annotations
from datetime import timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db, utcnow
from ..deps import ApiError, admin, current_user, org_of, staff
from ..models import CreditGrant, Plan, PlanAssignment, PlanModel, SpendingLimit, Team, User
from ..schemas import AssignIn, BudgetIn, CreditIn, LimitIn, PlanIn
from ..services import audit
from ..services.limits import usage_status

router = APIRouter(prefix="/api/v1", tags=["Plans, credits and limits"])


def _plan_out(db: Session, p: Plan) -> dict:
    ids = list(db.scalars(select(PlanModel.model_id).where(PlanModel.plan_id == p.id)))
    ass = list(db.scalars(select(PlanAssignment).where(PlanAssignment.plan_id == p.id)))
    return {"id": p.id, "name": p.name, "allowance": p.allowance, "period": p.period,
            "rate_limit_per_min": p.rate_limit_per_min, "model_ids": ids,
            "user_count": sum(1 for a in ass if a.user_id), "team_count": sum(1 for a in ass if a.team_id)}


@router.get("/plans")
def list_plans(me: User = Depends(staff), db: Session = Depends(get_db)):
    return {"items": [_plan_out(db, p) for p in db.scalars(select(Plan).where(Plan.org_id == me.org_id).order_by(Plan.name))]}


def _set_models(db: Session, plan: Plan, ids: list[int]) -> None:
    for r in db.scalars(select(PlanModel).where(PlanModel.plan_id == plan.id)): db.delete(r)
    db.flush()
    for i in set(ids): db.add(PlanModel(plan_id=plan.id, model_id=i))


@router.post("/plans", status_code=201)
def create_plan(body: PlanIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    if db.scalar(select(Plan.id).where(Plan.org_id == me.org_id, Plan.name == body.name.strip())):
        raise ApiError(409, "conflict", "A plan with this name already exists.")
    p = Plan(org_id=me.org_id, name=body.name.strip(), allowance=body.allowance, period=body.period,
             rate_limit_per_min=body.rate_limit_per_min)
    db.add(p); db.flush(); _set_models(db, p, body.model_ids)
    audit.add(db, me.org_id, me.id, "plan.create", "plan", p.id, {"name": p.name}); db.commit()
    return _plan_out(db, p)


@router.put("/plans/{pid}")
def update_plan(pid: int, body: PlanIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    p = db.get(Plan, pid)
    if not p or p.org_id != me.org_id: raise ApiError(404, "not_found", "The plan does not exist.")
    p.name = body.name.strip(); p.allowance = body.allowance; p.period = body.period
    p.rate_limit_per_min = body.rate_limit_per_min; _set_models(db, p, body.model_ids)
    audit.add(db, me.org_id, me.id, "plan.update", "plan", p.id, {"name": p.name}); db.commit()
    return _plan_out(db, p)


@router.delete("/plans/{pid}", status_code=204)
def delete_plan(pid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    p = db.get(Plan, pid)
    if not p or p.org_id != me.org_id: raise ApiError(404, "not_found", "The plan does not exist.")
    if db.scalar(select(PlanAssignment.id).where(PlanAssignment.plan_id == pid)):
        raise ApiError(409, "conflict", "This plan is assigned to users or teams. Unassign it first.")
    for r in db.scalars(select(PlanModel).where(PlanModel.plan_id == pid)): db.delete(r)
    audit.add(db, me.org_id, me.id, "plan.delete", "plan", pid, {"name": p.name}); db.delete(p); db.commit()


@router.get("/plan-assignments")
def list_assignments(me: User = Depends(staff), db: Session = Depends(get_db)):
    return {"items": [{"id": a.id, "plan_id": a.plan_id, "user_id": a.user_id, "team_id": a.team_id}
                      for a in db.scalars(select(PlanAssignment))]}


@router.put("/plan-assignments")
def assign(body: AssignIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    if (body.user_id is None) == (body.team_id is None):
        raise ApiError(422, "validation_error", "Choose either a user or a team.")
    col = PlanAssignment.user_id if body.user_id else PlanAssignment.team_id
    target = body.user_id or body.team_id
    ex = db.scalar(select(PlanAssignment).where(col == target))
    if body.plan_id is None:
        if ex: db.delete(ex)
    else:
        plan = db.get(Plan, body.plan_id)
        if not plan or plan.org_id != me.org_id: raise ApiError(404, "not_found", "The plan does not exist.")
        if body.user_id and not db.get(User, body.user_id): raise ApiError(404, "not_found", "The user does not exist.")
        if body.team_id and not db.get(Team, body.team_id): raise ApiError(404, "not_found", "The team does not exist.")
        if ex: ex.plan_id = body.plan_id
        else: db.add(PlanAssignment(plan_id=body.plan_id, user_id=body.user_id, team_id=body.team_id))
    audit.add(db, me.org_id, me.id, "plan.assign", "user" if body.user_id else "team", target, {"plan_id": body.plan_id})
    db.commit()
    return {"status": "ok"}


@router.get("/credits")
def list_credits(user_id: int | None = None, me: User = Depends(admin), db: Session = Depends(get_db)):
    stmt = select(CreditGrant).order_by(CreditGrant.granted_at.desc()).limit(200)
    if user_id: stmt = stmt.where(CreditGrant.user_id == user_id)
    now = utcnow(); names = {u.id: u.name for u in db.scalars(select(User).where(User.org_id == me.org_id))}
    return {"items": [{"id": g.id, "user_id": g.user_id, "user_name": names.get(g.user_id), "amount": g.amount, "reason": g.reason,
                       "granted_at": g.granted_at, "expires_at": g.expires_at, "active": g.expires_at > now,
                       "granted_by": names.get(g.granted_by)} for g in db.scalars(stmt)]}


@router.post("/credits", status_code=201)
def grant_credit(body: CreditIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    u = db.get(User, body.user_id)
    if not u or u.org_id != me.org_id: raise ApiError(404, "not_found", "The user does not exist.")
    exp = body.expires_at or (utcnow() + timedelta(days=30))
    if exp <= utcnow(): raise ApiError(422, "validation_error", "The expiry date must be in the future.")
    g = CreditGrant(user_id=u.id, granted_by=me.id, amount=body.amount, reason=body.reason, expires_at=exp)
    db.add(g); db.flush()
    audit.add(db, me.org_id, me.id, "credit.grant", "user", u.id, {"amount": str(body.amount), "expires_at": exp.isoformat()})
    db.commit()
    return {"id": g.id}


@router.get("/limits")
def list_limits(me: User = Depends(staff), db: Session = Depends(get_db)):
    users = {u.id: u.name for u in db.scalars(select(User).where(User.org_id == me.org_id))}
    return {"items": [{"id": l.id, "user_id": l.user_id, "user_name": users.get(l.user_id), "period": l.period,
                       "amount": l.amount, "action": l.action, "alert_thresholds": l.alert_thresholds}
                      for l in db.scalars(select(SpendingLimit)) if l.user_id in users]}


@router.put("/limits")
def set_limit(body: LimitIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    u = db.get(User, body.user_id)
    if not u or u.org_id != me.org_id: raise ApiError(404, "not_found", "The user does not exist.")
    ex = db.scalar(select(SpendingLimit).where(SpendingLimit.user_id == u.id, SpendingLimit.period == body.period))
    if body.amount is None:
        if ex: db.delete(ex)
    elif ex:
        ex.amount = body.amount; ex.action = body.action; ex.alert_thresholds = body.alert_thresholds
    else:
        db.add(SpendingLimit(user_id=u.id, period=body.period, amount=body.amount, action=body.action,
                             alert_thresholds=body.alert_thresholds))
    audit.add(db, me.org_id, me.id, "limit.set", "user", u.id,
              {"period": body.period, "amount": None if body.amount is None else str(body.amount), "action": body.action})
    db.commit()
    return {"status": "ok"}


@router.get("/org/budget")
def get_budget(me: User = Depends(staff), db: Session = Depends(get_db)):
    o = org_of(db, me)
    return {"currency": o.currency, "timezone": o.timezone, "monthly_budget": o.monthly_budget, "budget_action": o.budget_action,
            "alert_thresholds": o.alert_thresholds, "anomaly_multiplier": o.anomaly_multiplier, "default_rate_limit": o.default_rate_limit}


@router.put("/org/budget")
def set_budget(body: BudgetIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    if any(t < 1 or t > 200 for t in body.alert_thresholds):
        raise ApiError(422, "validation_error", "Alert thresholds must be between 1 and 200 percent.")
    o = org_of(db, me)
    o.monthly_budget = body.monthly_budget; o.budget_action = body.budget_action
    o.alert_thresholds = sorted(set(body.alert_thresholds)); o.anomaly_multiplier = body.anomaly_multiplier
    o.default_rate_limit = body.default_rate_limit
    audit.add(db, me.org_id, me.id, "org.budget", "organization", o.id,
              {"monthly_budget": None if body.monthly_budget is None else str(body.monthly_budget), "action": body.budget_action})
    db.commit()
    return get_budget(me, db)


@router.get("/my/status")
def my_status(me: User = Depends(current_user), db: Session = Depends(get_db)):
    return usage_status(db, me, org_of(db, me))
