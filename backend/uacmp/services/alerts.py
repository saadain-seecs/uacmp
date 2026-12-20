from __future__ import annotations
import logging, smtplib
from datetime import date, timedelta
from decimal import Decimal
from email.message import EmailMessage
from math import floor
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..config import settings
from ..db import session_scope, utcnow
from ..models import Alert, DailyUsageSummary, Organization, SpendingLimit, User
from .costs import local_date, money, period_start
from .limits import counter_value

log = logging.getLogger("uacmp.alerts")
_NAME = {"day": "daily", "week": "weekly", "month": "monthly"}


def send_email(to: list[str], subject: str, body: str, attachments: list[tuple[str, bytes, str]] | None = None) -> str:
    """Returns 'sent', 'failed' or 'not_configured'. A failure never stops the in-app alert (UC-10)."""
    if not settings.smtp_host:
        log.info("email not configured; would send %r to %s", subject, to); return "not_configured"
    msg = EmailMessage(); msg["From"] = settings.smtp_from; msg["To"] = ", ".join(to); msg["Subject"] = subject
    msg.set_content(body)
    for name, data, mime in attachments or []:
        main, sub = mime.split("/"); msg.add_attachment(data, maintype=main, subtype=sub, filename=name)
    for attempt in range(3):
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as s:
                s.starttls()
                if settings.smtp_user: s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
            return "sent"
        except Exception as ex:  # noqa: BLE001
            log.warning("smtp attempt %s failed: %s", attempt + 1, ex)
    return "failed"


def _recipients(db: Session, org_id: int, user: User | None) -> list[str]:
    to = [u.email for u in db.scalars(select(User).where(User.org_id == org_id, User.role == "administrator", User.status == "active"))]
    if user and user.email not in to: to.append(user.email)
    return to


def _raise(db: Session, org: Organization, *, kind: str, scope: str, user: User | None, threshold: int | None,
           start: date, record_id: int | None, message: str, context: dict) -> Alert | None:
    a = Alert(org_id=org.id, user_id=user.id if user else None, kind=kind, scope=scope, threshold=threshold,
              threshold_key=threshold or 0, user_key=user.id if user else 0, period_start=start,
              trigger_record_id=record_id, message=message, context=context)
    try:
        with db.begin_nested(): db.add(a); db.flush()
    except IntegrityError:
        return None   # this threshold already alerted in this period
    a.email_status = send_email(_recipients(db, org.id, user if scope == "user_limit" else None),
                                f"UACMP alert: {message}", f"{message}\n\nOpen UACMP to see the requests behind it: {settings.public_url}/alerts")
    return a


def check_thresholds(db: Session, user_id: int, record_id: int | None) -> list[Alert]:
    """SDS 4.5.5. Each threshold fires once per period thanks to the unique index."""
    user = db.get(User, user_id); org = db.get(Organization, user.org_id); now = utcnow(); created: list[Alert] = []
    targets = []
    for lim in db.scalars(select(SpendingLimit).where(SpendingLimit.user_id == user_id)):
        targets.append(("user_limit", lim.amount, lim.alert_thresholds or org.alert_thresholds, lim.period, user_id,
                        f"{user.name} reached {{pct}}% of their {_NAME[lim.period]} limit"))
    if org.monthly_budget is not None:
        targets.append(("org_budget", org.monthly_budget, org.alert_thresholds, "month", org.id,
                        "Organization spend reached {pct}% of the monthly budget"))
    for scope, limit, thresholds, period, owner, tmpl in targets:
        start = period_start(now, period, org.timezone)
        spent = counter_value(db, "user" if scope == "user_limit" else "org", owner, period, start)
        pct = floor(Decimal(100) * spent / Decimal(limit))
        for th in sorted(int(t) for t in thresholds):
            if pct < th: break
            msg = tmpl.format(pct=th) + f" ({money(spent, org.currency)} of {money(limit, org.currency)})"
            a = _raise(db, org, kind="threshold", scope=scope, user=user if scope == "user_limit" else None, threshold=th,
                       start=start, record_id=record_id, message=msg,
                       context={"spent": str(spent), "limit": str(limit), "period": period, "percent": pct})
            if a: created.append(a)
    db.commit()
    return created


def check_anomalies(db: Session, today: date | None = None) -> list[Alert]:
    """SDS 4.5.6: today's spend far above the user's 7-day average (FR-ALR-03)."""
    created: list[Alert] = []
    for org in db.scalars(select(Organization)):
        d = today or local_date(utcnow(), org.timezone)
        for u in db.scalars(select(User).where(User.org_id == org.id, User.status == "active")):
            def day_cost(x: date) -> Decimal:
                return sum((Decimal(r.cost) for r in db.scalars(select(DailyUsageSummary).where(
                    DailyUsageSummary.user_id == u.id, DailyUsageSummary.day == x))), Decimal(0))
            spent = day_cost(d)
            avg = sum((day_cost(d - timedelta(days=i)) for i in range(1, 8)), Decimal(0)) / 7
            if avg > 0 and spent >= Decimal(org.anomaly_min_amount) and spent > Decimal(org.anomaly_multiplier) * avg:
                a = _raise(db, org, kind="anomaly", scope="user_limit", user=u, threshold=None, start=d, record_id=None,
                           message=f"{u.name}'s spend today ({money(spent, org.currency)}) is {spent / avg:.1f}x their recent daily average",
                           context={"spent_today": str(spent), "average": str(avg.quantize(Decimal('0.01')))})
                if a: created.append(a)
    db.commit()
    return created


def alert_job(user_id: int, record_id: int | None) -> None:
    try:
        with session_scope() as db: check_thresholds(db, user_id, record_id)
    except Exception:  # noqa: BLE001  alert problems must never break a request
        log.exception("alert check failed")
