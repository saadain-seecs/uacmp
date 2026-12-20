"""Demo data for UACMP. Run:  python -m uacmp.seed [--reset]

Creates one organization with realistic users, teams, plans, limits and about 60 days of usage,
using mock provider keys, so the product can be explored without paying any provider.
All prices are SAMPLE prices: set the real ones in the Prices screen before relying on any cost.
"""
from __future__ import annotations
import argparse, math, random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select
from .db import Base, SessionLocal, engine, utcnow
from .main import init_db
from .models import *   # noqa: F401,F403
from .security import hash_password, new_gateway_key, vault
from .services.costs import compute_cost, local_date, period_start, prices
from .services import alerts as alert_service

DEMO_PASSWORD = "Refactr#2026"
MODELS = [  # provider, name, in, out, enabled
    ("openai", "gpt-4o-mini", "0.15", "0.60", True), ("openai", "gpt-4o", "2.50", "10.00", True),
    ("gemini", "gemini-2.5-flash", "0.30", "2.50", True), ("gemini", "gemini-2.5-pro", "1.25", "10.00", True),
    ("deepseek", "deepseek-chat", "0.28", "0.42", True), ("deepseek", "deepseek-reasoner", "0.28", "0.42", False),
]
TEAMS = ["Platform", "Data Science", "Product", "Support Automation"]
USERS = [  # name, email, role, team, intensity, favourite models
    ("Hira Siddiqui", "admin@refactr.net", "administrator", "Platform", 0.5, ["gpt-4o-mini", "gemini-2.5-flash"]),
    ("Omar Farooq", "omar@refactr.net", "viewer", None, 0.0, []),
    ("Ayesha Rahman", "ayesha@refactr.net", "member", "Platform", 1.6, ["gpt-4o", "gpt-4o-mini", "gemini-2.5-pro"]),
    ("Bilal Ahmed", "bilal@refactr.net", "member", "Platform", 1.1, ["gpt-4o-mini", "deepseek-chat"]),
    ("Daniyal Khan", "daniyal@refactr.net", "member", "Data Science", 2.2, ["gemini-2.5-pro", "gpt-4o", "gemini-2.5-flash"]),
    ("Fatima Noor", "fatima@refactr.net", "member", "Data Science", 1.4, ["gemini-2.5-flash", "gemini-2.5-pro"]),
    ("Hamza Sheikh", "hamza@refactr.net", "member", "Product", 0.8, ["gpt-4o-mini", "gemini-2.5-flash"]),
    ("Iqra Malik", "iqra@refactr.net", "member", "Product", 0.6, ["gpt-4o-mini"]),
    ("Junaid Ali", "junaid@refactr.net", "member", "Support Automation", 2.8, ["gpt-4o-mini", "deepseek-chat", "gemini-2.5-flash"]),
    ("Kiran Aslam", "kiran@refactr.net", "member", "Support Automation", 1.9, ["deepseek-chat", "gpt-4o-mini"]),
    ("Laiba Tariq", "laiba@refactr.net", "member", "Data Science", 1.0, ["gemini-2.5-flash", "gpt-4o"]),
    ("Mustafa Raza", "mustafa@refactr.net", "member", None, 0.4, ["gpt-4o-mini"]),
]
TAGS = ["chat-assistant", "doc-summaries", "ticket-triage", "embeddings-eval", "code-review", "onboarding-bot", None, None]


def seed(reset: bool = False, days: int = 60, seed_value: int = 7) -> None:
    if reset:
        Base.metadata.drop_all(engine)
    init_db()
    db = SessionLocal()
    if db.scalar(select(Organization.id)):
        print("Database already has data. Use --reset to rebuild."); return
    rnd = random.Random(seed_value)
    now = utcnow(); today = local_date(now, "Asia/Karachi")
    org = Organization(name="Refactr", currency="USD", timezone="Asia/Karachi", monthly_budget=Decimal("1200"), budget_action="notify",
                       alert_thresholds=[50, 80, 100], anomaly_multiplier=Decimal("3"), anomaly_min_amount=Decimal("2"), default_rate_limit=120)
    db.add(org); db.flush()
    teams = {n: Team(org_id=org.id, name=n) for n in TEAMS}; db.add_all(teams.values()); db.flush()
    pw = hash_password(DEMO_PASSWORD)
    users = {}
    for name, email, role, team, _i, _m in USERS:
        u = User(org_id=org.id, name=name, email=email, role=role, team_id=teams[team].id if team else None, password_hash=pw,
                 last_login_at=now - timedelta(hours=rnd.randint(1, 70)), created_at=now - timedelta(days=days + 10))
        db.add(u); users[email] = u
    db.flush()
    for prov, key in (("openai", "mock-openai-9f3a"), ("gemini", "mock-gemini-71c2"), ("deepseek", "mock-deepseek-b04d")):
        db.add(ProviderKey(org_id=org.id, provider=prov, encrypted_key=vault.encrypt(key), key_last4=key[-4:]))
    models = {}
    for prov, name, pin, pout, en in MODELS:
        m = Model(org_id=org.id, provider=prov, model_name=name, enabled=en); db.add(m); db.flush(); models[name] = m
        db.add(ModelPrice(model_id=m.id, input_price=Decimal(pin), output_price=Decimal(pout), unit_tokens=1_000_000, currency="USD",
                          effective_from=now - timedelta(days=days + 30)))
    # a price change midway through, so the history and "past records keep their price" are visible
    db.add(ModelPrice(model_id=models["gemini-2.5-flash"].id, input_price=Decimal("0.30"), output_price=Decimal("2.50"), unit_tokens=1_000_000,
                      currency="USD", effective_from=now - timedelta(days=days + 29)))
    db.flush()
    plans = {
        "Standard": Plan(org_id=org.id, name="Standard", allowance=Decimal("150"), period="month", rate_limit_per_min=60),
        "Power": Plan(org_id=org.id, name="Power", allowance=Decimal("400"), period="month", rate_limit_per_min=180),
        "Light": Plan(org_id=org.id, name="Light", allowance=Decimal("40"), period="month", rate_limit_per_min=30),
    }
    db.add_all(plans.values()); db.flush()
    for p, names in ((plans["Light"], ["gpt-4o-mini", "gemini-2.5-flash", "deepseek-chat"]),):
        for n in names: db.add(PlanModel(plan_id=p.id, model_id=models[n].id))
    for t, p in (("Platform", "Power"), ("Data Science", "Power"), ("Product", "Standard"), ("Support Automation", "Standard")):
        db.add(PlanAssignment(plan_id=plans[p].id, team_id=teams[t].id))
    db.add(PlanAssignment(plan_id=plans["Light"].id, user_id=users["mustafa@refactr.net"].id))
    db.flush()
    admin = users["admin@refactr.net"]
    db.add(CreditGrant(user_id=users["junaid@refactr.net"].id, granted_by=admin.id, amount=Decimal("60"), reason="Support backlog clean-up",
                       granted_at=now - timedelta(days=9), expires_at=now + timedelta(days=21)))
    for em, per, amt, act in (("junaid@refactr.net", "month", "25", "block"), ("daniyal@refactr.net", "month", "280", "notify"),
                              ("ayesha@refactr.net", "month", "200", "notify"), ("kiran@refactr.net", "day", "3", "block"),
                              ("mustafa@refactr.net", "month", "1", "block")):
        db.add(SpendingLimit(user_id=users[em].id, period=per, amount=Decimal(amt), action=act))
    db.add(UserModelAccess(user_id=users["iqra@refactr.net"].id, model_id=models["gpt-4o"].id, allowed=False))
    for em in ("ayesha@refactr.net", "daniyal@refactr.net", "junaid@refactr.net"):
        raw, prefix, h = new_gateway_key()
        db.add(GatewayKey(user_id=users[em].id, label="production" if em.startswith("a") else "notebook", key_prefix=prefix, key_hash=h,
                          last_used_at=now - timedelta(minutes=rnd.randint(2, 600))))
    db.flush(); db.commit()

    # ---- usage: a weekday-heavy pattern with slow growth and one spike
    prices.clear()
    ids = {m.model_name: (m.id, db.scalars(select(ModelPrice).where(ModelPrice.model_id == m.id).order_by(ModelPrice.effective_from.desc())).first()) for m in models.values()}
    records, summ, counters = [], {}, defaultdict(Decimal)
    spike_user, spike_day = users["kiran@refactr.net"], today
    n_id = 0
    for back in range(days, -1, -1):
        day = today - timedelta(days=back)
        weekday = day.weekday()
        dayf = (0.28 if weekday >= 5 else 1.0) * (0.75 + 0.5 * (days - back) / days) * rnd.uniform(0.85, 1.15)
        for name, email, role, team, intensity, favs in USERS:
            if not favs: continue
            u = users[email]
            n = int(max(0, rnd.gauss(42 * intensity * dayf, 9 * dayf)))
            if u is spike_user and day == spike_day: n *= 7
            for _ in range(n):
                mname = rnd.choices(favs, weights=[3] + [2] * (len(favs) - 1))[0]
                mid, price = ids[mname]
                secs = rnd.randint(7 * 3600 + 1800, 22 * 3600) if rnd.random() < 0.9 else rnd.randint(0, 86399)
                local_midnight = datetime(day.year, day.month, day.day, tzinfo=__import__("zoneinfo").ZoneInfo("Asia/Karachi"))
                at = (local_midnight + timedelta(seconds=secs)).astimezone(timezone.utc)
                if at > now: continue
                heavy = mname in ("gpt-4o", "gemini-2.5-pro", "deepseek-reasoner")
                tin = int(min(400000, rnd.lognormvariate(math.log(36000 if heavy else 12500), 0.8)))
                tout = int(min(30000, rnd.lognormvariate(math.log(9500 if heavy else 3600), 0.7)))
                r = rnd.random()
                if r < 0.025: status, err, cost, tin2, tout2 = "provider_error", "provider_error", Decimal(0), None, None
                elif r < 0.035: status, err, cost, tin2, tout2 = "refused", "rate_limit_exceeded", Decimal(0), None, None
                else: status, err, cost, tin2, tout2 = "success", None, compute_cost(tin, tout, price), tin, tout
                n_id += 1
                records.append(UsageRecord(request_id=f"seed-{seed_value}-{n_id:07d}", org_id=org.id, user_id=u.id, model_id=mid, requested_at=at,
                    status=status, error_code=err, input_tokens=tin2, output_tokens=tout2, cost=cost, price_id=price.id if status == "success" else None,
                    latency_ms=int(rnd.lognormvariate(math.log(1500 if heavy else 650), 0.5)) if status == "success" else None,
                    is_estimated=False, project_tag=rnd.choice(TAGS), source="gateway"))
                if status == "success":
                    k = (day, u.id, mid); s = summ.setdefault(k, [0, 0, 0, Decimal(0)])
                    s[0] += 1; s[1] += tin; s[2] += tout; s[3] += cost
                    for p in ("day", "week", "month"):
                        counters[("user", u.id, p, period_start(at, p, org.timezone))] += cost
                    counters[("org", org.id, "month", period_start(at, "month", org.timezone))] += cost
    db.bulk_save_objects(records)
    for (d, uid, mid), s in summ.items():
        db.add(DailyUsageSummary(day=d, user_id=uid, model_id=mid, request_count=s[0], input_tokens=s[1], output_tokens=s[2], cost=s[3]))
    for (scope, owner, p, st), v in counters.items():
        db.add(SpendCounter(scope=scope, owner_id=owner, period=p, period_start=st, spent=v))
    db.commit()

    # ---- alerts via the real alert code, then audit trail
    for u in users.values():
        if u.role == "member": alert_service.check_thresholds(db, u.id, None)
    alert_service.check_anomalies(db)
    for a in db.scalars(select(Alert).order_by(Alert.id)).all()[:-4]: a.read_at = now - timedelta(days=1)
    for i, (act, tt, det) in enumerate([("provider_key.add", "provider_key", {"provider": "openai"}), ("provider_key.add", "provider_key", {"provider": "gemini"}),
            ("model.enable", "model", {"model": "gpt-4o"}), ("plan.create", "plan", {"name": "Power"}), ("credit.grant", "user", {"amount": "60"}),
            ("limit.set", "user", {"period": "month", "amount": "260"}), ("org.budget", "organization", {"monthly_budget": "1200"})]):
        db.add(AuditLog(org_id=org.id, actor_id=admin.id, action=act, target_type=tt, target_id=1, details=det, created_at=now - timedelta(days=days - 3 * i)))
    db.add(ReportSchedule(org_id=org.id, report_type="monthly", recipients=["finance@refactr.net"], day_of_month=1))
    db.commit(); db.close()
    print(f"Seeded {len(records):,} usage records. Sign in as admin@refactr.net / {DEMO_PASSWORD}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--reset", action="store_true"); ap.add_argument("--days", type=int, default=60)
    a = ap.parse_args(); seed(a.reset, a.days)
