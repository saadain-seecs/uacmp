from sqlalchemy.orm import Session
from ..models import AuditLog


def add(db: Session, org_id: int, actor_id, action: str, target_type: str | None = None,
        target_id: int | None = None, details: dict | None = None) -> None:
    """Never pass secrets in details. Entries cannot be edited or deleted (FR-AUD-01, 02)."""
    db.add(AuditLog(org_id=org_id, actor_id=actor_id, action=action, target_type=target_type,
                    target_id=target_id, details=details))
