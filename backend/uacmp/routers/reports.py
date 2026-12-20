from __future__ import annotations
from datetime import date
from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import ApiError, admin, org_of, staff
from ..models import ReportSchedule, User
from ..schemas import ScheduleIn
from ..services import audit, reports as R
from ..services.costs import local_date
from ..db import utcnow

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])


def _ref(org, d): return d or local_date(utcnow(), org.timezone)


@router.get("/{kind}")
def get_report(kind: str, ref: date | None = None, format: str = "json", me: User = Depends(staff), db: Session = Depends(get_db)):
    if kind not in ("daily", "weekly", "monthly"): raise ApiError(404, "not_found", "Unknown report type.")
    org = org_of(db, me); rep = R.build(db, org, kind, _ref(org, ref))
    if format == "csv":
        return Response(R.to_csv(rep), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="uacmp-{kind}-{rep["start"]}.csv"'})
    if format == "pdf":
        return Response(R.to_pdf(rep, org.name), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="uacmp-{kind}-{rep["start"]}.pdf"'})
    return rep


@router.get("/schedules/list")
def schedules(me: User = Depends(admin), db: Session = Depends(get_db)):
    return {"items": [{"id": s.id, "report_type": s.report_type, "recipients": s.recipients, "day_of_month": s.day_of_month, "last_run_at": s.last_run_at}
                      for s in db.scalars(select(ReportSchedule).where(ReportSchedule.org_id == me.org_id))]}


@router.post("/schedules", status_code=201)
def add_schedule(body: ScheduleIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    s = ReportSchedule(org_id=me.org_id, report_type="monthly", recipients=[str(r) for r in body.recipients], day_of_month=body.day_of_month)
    db.add(s); db.flush(); audit.add(db, me.org_id, me.id, "report_schedule.create", "report_schedule", s.id, {"recipients": s.recipients}); db.commit()
    return {"id": s.id}


@router.delete("/schedules/{sid}", status_code=204)
def del_schedule(sid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    s = db.get(ReportSchedule, sid)
    if not s or s.org_id != me.org_id: raise ApiError(404, "not_found", "The schedule does not exist.")
    audit.add(db, me.org_id, me.id, "report_schedule.delete", "report_schedule", s.id, None); db.delete(s); db.commit()
