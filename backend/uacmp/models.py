from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from sqlalchemy import (JSON, BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, Numeric,
                        String, Text, UniqueConstraint, event)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base, UTCDateTime, utcnow

Money = Numeric(18, 8)
BigPK = BigInteger().with_variant(Integer, "sqlite")  # SQLite only autoincrements INTEGER primary keys


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi")
    monthly_budget: Mapped[Optional[Decimal]] = mapped_column(Money, nullable=True)
    budget_action: Mapped[str] = mapped_column(String(10), default="notify")
    alert_thresholds: Mapped[list] = mapped_column(JSON, default=lambda: [50, 80, 100])
    anomaly_multiplier: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("3.0"))
    anomaly_min_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("1"))
    default_rate_limit: Mapped[int] = mapped_column(Integer, default=60)


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("org_id", "name"),)
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str] = mapped_column(String(100))


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("teams.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(20), default="member")
    status: Mapped[str] = mapped_column(String(20), default="active")
    password_hash: Mapped[str] = mapped_column(Text)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    team: Mapped[Optional[Team]] = relationship(lazy="joined")
    __table_args__ = (CheckConstraint("role in ('administrator','member','viewer')"),
                      CheckConstraint("status in ('active','deactivated')"))


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)


class GatewayKey(Base):
    __tablename__ = "gateway_keys"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    label: Mapped[str] = mapped_column(String(100))
    key_prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(10), default="active")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)


class ProviderKey(Base):
    __tablename__ = "provider_keys"
    __table_args__ = (UniqueConstraint("org_id", "provider"),)
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    provider: Mapped[str] = mapped_column(String(20))
    encrypted_key: Mapped[str] = mapped_column(Text)  # base64 of nonce + AES-GCM ciphertext
    key_last4: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Model(Base):
    __tablename__ = "models"
    __table_args__ = (UniqueConstraint("org_id", "provider", "model_name"),)
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    provider: Mapped[str] = mapped_column(String(20))
    model_name: Mapped[str] = mapped_column(String(100))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class ModelPrice(Base):
    __tablename__ = "model_prices"
    __table_args__ = (UniqueConstraint("model_id", "effective_from"),)
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), index=True)
    input_price: Mapped[Decimal] = mapped_column(Money)
    output_price: Mapped[Decimal] = mapped_column(Money)
    unit_tokens: Mapped[int] = mapped_column(Integer, default=1_000_000)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    effective_from: Mapped[datetime] = mapped_column(UTCDateTime)


class UserModelAccess(Base):
    __tablename__ = "user_model_access"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), primary_key=True)
    allowed: Mapped[bool] = mapped_column(Boolean, default=False)


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (UniqueConstraint("org_id", "name"),)
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str] = mapped_column(String(100))
    allowance: Mapped[Optional[Decimal]] = mapped_column(Money, nullable=True)
    period: Mapped[str] = mapped_column(String(10), default="month")
    rate_limit_per_min: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)


class PlanModel(Base):
    __tablename__ = "plan_models"
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), primary_key=True)


class PlanAssignment(Base):
    __tablename__ = "plan_assignments"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"))
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, unique=True)
    team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("teams.id"), nullable=True, unique=True)
    __table_args__ = (CheckConstraint("(user_id is null) <> (team_id is null)"),)


class CreditGrant(Base):
    __tablename__ = "credit_grants"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    granted_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[Decimal] = mapped_column(Money)
    reason: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)


class SpendingLimit(Base):
    __tablename__ = "spending_limits"
    __table_args__ = (UniqueConstraint("user_id", "period"),)
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    period: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(Money)
    action: Mapped[str] = mapped_column(String(10), default="block")
    alert_thresholds: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)


class SpendCounter(Base):
    __tablename__ = "spend_counters"
    scope: Mapped[str] = mapped_column(String(10), primary_key=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    period: Mapped[str] = mapped_column(String(10), primary_key=True)
    period_start: Mapped[date] = mapped_column(Date, primary_key=True)
    spent: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))


class UsageRecord(Base):
    __tablename__ = "usage_records"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    request_id: Mapped[str] = mapped_column(String(36), unique=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    gateway_key_id: Mapped[Optional[int]] = mapped_column(ForeignKey("gateway_keys.id"), nullable=True)
    model_id: Mapped[Optional[int]] = mapped_column(ForeignKey("models.id"), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(String(20))
    error_code: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    input_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    cost: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    price_id: Mapped[Optional[int]] = mapped_column(ForeignKey("model_prices.id"), nullable=True)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    project_tag: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(12), default="gateway")  # gateway | playground
    __table_args__ = (Index("ix_usage_user_time", "user_id", "requested_at"),
                      Index("ix_usage_model_time", "model_id", "requested_at"),
                      Index("ix_usage_time", "requested_at"))


class DailyUsageSummary(Base):
    __tablename__ = "daily_usage_summaries"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), primary_key=True)
    request_count: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(BigInteger, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger, default=0)
    cost: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    __table_args__ = (Index("ix_dus_user_day", "user_id", "day"),)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(12))        # threshold | anomaly
    scope: Mapped[str] = mapped_column(String(12))       # user_limit | org_budget
    threshold: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    threshold_key: Mapped[int] = mapped_column(Integer, default=0)  # 0 for anomalies; part of the duplicate guard
    user_key: Mapped[int] = mapped_column(Integer, default=0)       # 0 for organisation alerts; NULL-safe duplicate guard
    period_start: Mapped[date] = mapped_column(Date)
    trigger_record_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usage_records.id"), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    context: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    read_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    email_status: Mapped[str] = mapped_column(String(16), default="not_configured")
    user_seen_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    __table_args__ = (UniqueConstraint("org_id", "kind", "scope", "user_key", "threshold_key", "period_start",
                                       name="uq_alert_once_per_period"),)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    target_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    target_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


@event.listens_for(AuditLog, "before_update")
@event.listens_for(AuditLog, "before_delete")
def _audit_is_append_only(mapper, connection, target):  # FR-AUD-02, second line of defence after the DB trigger
    raise PermissionError("audit_log is append-only")


class ReportSchedule(Base):
    __tablename__ = "report_schedules"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    report_type: Mapped[str] = mapped_column(String(10), default="monthly")
    recipients: Mapped[list] = mapped_column(JSON)
    day_of_month: Mapped[int] = mapped_column(Integer, default=1)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
