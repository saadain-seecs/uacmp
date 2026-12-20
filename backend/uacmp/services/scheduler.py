from __future__ import annotations
import logging
from datetime import timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select
from ..config import settings
from ..db import session_scope, utcnow
from ..models import Organization, ReportSchedule
from . import alerts, reports
from .costs import local_date
from .recorder import replay_spool

log = logging.getLogger("uacmp.scheduler")


def _spool():
    try:
        n = replay_spool()
        if n: log.info("replayed %s spooled usage records", n)
    except Exception: log.exception("spool replay failed")


def _anomalies():
    try:
        with session_scope() as db: alerts.check_anomalies(db)
    except Exception: log.exception("anomaly check failed")


def run_report_schedules(force: bool = False) -> int:
    sent = 0
    with session_scope() as db:
        for s in db.scalars(select(ReportSchedule)):
            org = db.get(Organization, s.org_id); today = local_date(utcnow(), org.timezone)
            if not force and (today.day != s.day_of_month or (s.last_run_at and local_date(s.last_run_at, org.timezone) == today)): continue
            ref = (today.replace(day=1) - timedelta(days=1))            # the month that just ended
            rep = reports.build(db, org, "monthly", ref)
            alerts.send_email(s.recipients, f"UACMP {rep['title']}", f"Your {rep['title'].lower()} is attached.",
                              [(f"uacmp-monthly-{rep['start']}.pdf", reports.to_pdf(rep, org.name), "application/pdf"),
                               (f"uacmp-monthly-{rep['start']}.csv", reports.to_csv(rep), "text/csv")])
            s.last_run_at = utcnow(); sent += 1
    return sent


def _reports():
    try: run_report_schedules()
    except Exception: log.exception("scheduled reports failed")


def start() -> BackgroundScheduler | None:
    if not settings.scheduler_enabled: return None
    sch = BackgroundScheduler(timezone="UTC")
    sch.add_job(_spool, "interval", seconds=60, id="spool", max_instances=1)
    sch.add_job(_anomalies, "interval", hours=1, id="anomalies", max_instances=1)
    sch.add_job(_reports, "cron", hour=1, minute=0, id="reports", max_instances=1)
    sch.start(); return sch
