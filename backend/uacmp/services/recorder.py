from __future__ import annotations
import json, logging, os, threading, time
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional
from sqlalchemy.exc import IntegrityError, OperationalError, DBAPIError
from sqlalchemy.orm import Session
from ..config import settings
from ..db import SessionLocal, session_scope
from ..models import DailyUsageSummary, Organization, SpendCounter, UsageRecord
from .costs import local_date, period_start

log = logging.getLogger("uacmp.recorder")
_spool_lock = threading.Lock()


@dataclass
class UsageEntry:
    request_id: str
    org_id: int
    user_id: int
    model_id: Optional[int]
    requested_at: datetime
    status: str                       # success | refused | provider_error | timeout
    gateway_key_id: Optional[int] = None
    error_code: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    cost: Decimal = Decimal(0)
    price_id: Optional[int] = None
    latency_ms: Optional[int] = None
    is_estimated: bool = False
    project_tag: Optional[str] = None
    source: str = "gateway"

    def to_json(self) -> str:
        d = asdict(self); d["requested_at"] = self.requested_at.isoformat(); d["cost"] = str(self.cost)
        return json.dumps(d)

    @staticmethod
    def from_json(line: str) -> "UsageEntry":
        d = json.loads(line); d["requested_at"] = datetime.fromisoformat(d["requested_at"]); d["cost"] = Decimal(d["cost"])
        return UsageEntry(**d)


def _bump_counter(db: Session, scope: str, owner: int, period: str, start, cost: Decimal) -> None:
    pk = (scope, owner, period, start)
    row = db.get(SpendCounter, pk, with_for_update=True)
    if row is None: db.add(SpendCounter(scope=scope, owner_id=owner, period=period, period_start=start, spent=cost))
    else: row.spent = Decimal(row.spent) + cost


def save_entry(db: Session, e: UsageEntry) -> Optional[int]:
    """One transaction: usage record + daily summary + spend counters (SDS 4.5.2). Returns the record id, or None if already saved."""
    if db.query(UsageRecord.id).filter(UsageRecord.request_id == e.request_id).first():
        return None   # replay of a spooled record: idempotent
    org = db.get(Organization, e.org_id)
    rec = UsageRecord(request_id=e.request_id, org_id=e.org_id, user_id=e.user_id, gateway_key_id=e.gateway_key_id,
                      model_id=e.model_id, requested_at=e.requested_at, status=e.status, error_code=e.error_code,
                      input_tokens=e.input_tokens, output_tokens=e.output_tokens, cost=e.cost, price_id=e.price_id,
                      latency_ms=e.latency_ms, is_estimated=e.is_estimated, project_tag=e.project_tag, source=e.source)
    db.add(rec); db.flush()
    if e.status == "success" and e.model_id:
        day = local_date(e.requested_at, org.timezone)
        pk = (day, e.user_id, e.model_id)
        s = db.get(DailyUsageSummary, pk, with_for_update=True)
        if s is None:
            db.add(DailyUsageSummary(day=day, user_id=e.user_id, model_id=e.model_id, request_count=1,
                                     input_tokens=e.input_tokens or 0, output_tokens=e.output_tokens or 0, cost=e.cost))
        else:
            s.request_count += 1; s.input_tokens += e.input_tokens or 0; s.output_tokens += e.output_tokens or 0
            s.cost = Decimal(s.cost) + e.cost
        for p in ("day", "week", "month"):
            _bump_counter(db, "user", e.user_id, p, period_start(e.requested_at, p, org.timezone), e.cost)
        _bump_counter(db, "org", e.org_id, "month", period_start(e.requested_at, "month", org.timezone), e.cost)
    db.commit()
    return rec.id


def _spool_path() -> str:
    os.makedirs(settings.spool_dir, exist_ok=True)
    return os.path.join(settings.spool_dir, "usage-spool.jsonl")


def record_with_retry(e: UsageEntry) -> Optional[int]:
    """Retry with back-off, then spool to disk so no billable usage is lost (NFR-REL-02). Never raises to the caller."""
    for attempt in range(3):
        db = SessionLocal()
        try:
            return save_entry(db, e)
        except (OperationalError, DBAPIError, IntegrityError) as ex:
            db.rollback()
            if isinstance(ex, IntegrityError) and db.query(UsageRecord.id).filter(UsageRecord.request_id == e.request_id).first():
                return None
            time.sleep(0.2 * 2 ** attempt)
        finally:
            db.close()
    with _spool_lock, open(_spool_path(), "a") as f:
        f.write(e.to_json() + "\n")
    log.error("usage spooled request_id=%s", e.request_id)
    return None


def replay_spool() -> int:
    path = _spool_path()
    with _spool_lock:
        if not os.path.exists(path): return 0
        lines = [l for l in open(path).read().splitlines() if l.strip()]
    done, remaining = 0, []
    for i, line in enumerate(lines):
        try:
            with session_scope() as db: save_entry(db, UsageEntry.from_json(line))
            done += 1
        except Exception:
            remaining = lines[i:]; break   # database still unavailable: try again next minute
    with _spool_lock:
        if remaining: open(path, "w").write("\n".join(remaining) + "\n")
        else: os.remove(path)
    return done
