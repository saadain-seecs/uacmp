from __future__ import annotations
import threading, time
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import utcnow
from ..models import (CreditGrant, Model, Organization, Plan, PlanAssignment, PlanModel, SpendCounter, SpendingLimit,
                      User, UserModelAccess)
from .costs import money, period_start


_ADV = {"day": "daily", "week": "weekly", "month": "monthly"}


class Refusal(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message); self.status = status; self.code = code; self.message = message


@dataclass
class UserContext:
    user_id: int
    org_id: int
    name: str
    email: str
    role: str
    status: str
    team_id: Optional[int]
    gateway_key_id: Optional[int] = None


def plan_for(db: Session, user_id: int, team_id: Optional[int]) -> Optional[Plan]:
    """A user assignment overrides a team assignment."""
    a = db.scalar(select(PlanAssignment).where(PlanAssignment.user_id == user_id))
    if a is None and team_id:
        a = db.scalar(select(PlanAssignment).where(PlanAssignment.team_id == team_id))
    return db.get(Plan, a.plan_id) if a else None


def counter_value(db: Session, scope: str, owner: int, period: str, start) -> Decimal:
    row = db.get(SpendCounter, (scope, owner, period, start))
    return Decimal(row.spent) if row else Decimal(0)


def active_credits(db: Session, user_id: int, now: datetime) -> Decimal:
    return sum((Decimal(g.amount) for g in db.scalars(select(CreditGrant).where(
        CreditGrant.user_id == user_id, CreditGrant.expires_at > now))), Decimal(0))


def authorize(db: Session, ctx: UserContext, model: Model, plan: Optional[Plan]) -> None:
    if ctx.status != "active":
        raise Refusal(403, "user_deactivated", "This account is deactivated. Contact an administrator.")
    deny = Refusal(403, "model_disabled", f"The model {model.model_name} is not enabled for you.")
    if not model.enabled: raise deny
    acc = db.get(UserModelAccess, (ctx.user_id, model.id))
    if acc is not None and not acc.allowed: raise deny
    if plan is not None:
        allowed = set(db.scalars(select(PlanModel.model_id).where(PlanModel.plan_id == plan.id)))
        if allowed and model.id not in allowed: raise deny


def check_limits(db: Session, ctx: UserContext, org: Organization, plan: Optional[Plan], now: datetime) -> None:
    """Soft pre-check: the request that crosses a limit is allowed, so overshoot is at most one request (decision D4)."""
    cur = org.currency
    for lim in db.scalars(select(SpendingLimit).where(SpendingLimit.user_id == ctx.user_id)):
        spent = counter_value(db, "user", ctx.user_id, lim.period, period_start(now, lim.period, org.timezone))
        if spent >= lim.amount and lim.action == "block":
            raise Refusal(402, "spending_limit_reached",
                          f"Your {_ADV[lim.period]} limit of {money(lim.amount, cur)} has been reached.")
    if org.monthly_budget is not None and org.budget_action == "block":
        if counter_value(db, "org", org.id, "month", period_start(now, "month", org.timezone)) >= org.monthly_budget:
            raise Refusal(402, "spending_limit_reached", "The organization's monthly budget has been reached.")
    if plan is not None and plan.allowance is not None:
        spent = counter_value(db, "user", ctx.user_id, plan.period, period_start(now, plan.period, org.timezone))
        if spent >= Decimal(plan.allowance) + active_credits(db, ctx.user_id, now):
            raise Refusal(402, "credit_exhausted", "Your plan allowance and credits are used up.")


class RateLimiter:
    """Per-user token bucket held in memory (decision D9: single API process)."""

    def __init__(self):
        self._b: dict[int, list[float]] = {}; self._lock = threading.Lock()

    def allow(self, user_id: int, per_min: int) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            tokens, last = self._b.get(user_id, [float(per_min), now])
            tokens = min(float(per_min), tokens + (now - last) * per_min / 60.0)
            if tokens >= 1:
                self._b[user_id] = [tokens - 1, now]; return True, 0
            self._b[user_id] = [tokens, now]
            return False, max(1, int((1 - tokens) * 60 / per_min) + 1)

    def reset(self): 
        with self._lock: self._b.clear()


rate_limiter = RateLimiter()


def usage_status(db: Session, user: User, org: Organization) -> dict:
    """Everything the My Usage page needs about limits, plan and credit (FR-DASH-04, FR-SUB-04)."""
    now = utcnow(); out: dict = {"limits": [], "plan": None, "org_budget": None}
    for lim in db.scalars(select(SpendingLimit).where(SpendingLimit.user_id == user.id)):
        spent = counter_value(db, "user", user.id, lim.period, period_start(now, lim.period, org.timezone))
        out["limits"].append({"period": lim.period, "amount": lim.amount, "spent": spent, "action": lim.action,
                              "percent": float(min(Decimal(999), spent / lim.amount * 100))})
    plan = plan_for(db, user.id, user.team_id)
    if plan:
        spent = counter_value(db, "user", user.id, plan.period, period_start(now, plan.period, org.timezone))
        credits = active_credits(db, user.id, now)
        total = (Decimal(plan.allowance) if plan.allowance is not None else None)
        out["plan"] = {"name": plan.name, "period": plan.period, "allowance": plan.allowance, "spent": spent,
                       "credits": credits,
                       "remaining": (max(Decimal(0), total + credits - spent) if total is not None else None)}
    if org.monthly_budget is not None:
        spent = counter_value(db, "org", org.id, "month", period_start(now, "month", org.timezone))
        out["org_budget"] = {"amount": org.monthly_budget, "spent": spent, "action": org.budget_action}
    return out
