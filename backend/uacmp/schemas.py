from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field

Provider = Literal["openai", "gemini", "deepseek"]
Role = Literal["administrator", "member", "viewer"]
PeriodName = Literal["day", "week", "month"]
Action = Literal["block", "notify"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- gateway
class Message(Strict):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(Strict):
    provider: Provider
    model: str = Field(min_length=1, max_length=100)
    messages: list[Message] = Field(min_length=1, max_length=200)
    max_tokens: Optional[int] = Field(default=None, gt=0, le=200_000)
    temperature: Optional[float] = Field(default=None, ge=0, le=2)
    stream: bool = False
    project_tag: Optional[str] = Field(default=None, max_length=64)


# ---------- auth
class LoginIn(Strict):
    email: str
    password: str
    remember: bool = False


class ResetRequestIn(Strict):
    email: str


class ResetConfirmIn(Strict):
    token: str
    new_password: str = Field(min_length=10, max_length=128)


class ProfileIn(Strict):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    current_password: Optional[str] = None
    new_password: Optional[str] = Field(default=None, min_length=10, max_length=128)


# ---------- users
class UserCreate(Strict):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    role: Role = "member"
    team_id: Optional[int] = None
    password: Optional[str] = Field(default=None, min_length=10, max_length=128)


class UserPatch(Strict):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    role: Optional[Role] = None
    team_id: Optional[int] = None
    clear_team: bool = False


class TeamIn(Strict):
    name: str = Field(min_length=1, max_length=100)


# ---------- providers
class ProviderKeyIn(Strict):
    provider: Provider
    api_key: str = Field(min_length=8, max_length=500)


class ProviderKeyReplace(Strict):
    api_key: str = Field(min_length=8, max_length=500)


class ModelCreate(Strict):
    provider: Provider
    model_name: str = Field(min_length=1, max_length=100)
    input_price: Decimal = Field(ge=0)
    output_price: Decimal = Field(ge=0)
    unit_tokens: int = Field(default=1_000_000, gt=0)


class ModelPatch(Strict):
    enabled: bool


class PriceIn(Strict):
    input_price: Decimal = Field(ge=0)
    output_price: Decimal = Field(ge=0)
    unit_tokens: int = Field(default=1_000_000, gt=0)
    effective_from: Optional[datetime] = None


class RecalcIn(Strict):
    model_id: int
    start: date = Field(alias="from")
    end: date = Field(alias="to")
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ModelAccessIn(Strict):
    denied_model_ids: list[int]


# ---------- plans / limits
class PlanIn(Strict):
    name: str = Field(min_length=1, max_length=100)
    allowance: Optional[Decimal] = Field(default=None, gt=0)
    period: PeriodName = "month"
    rate_limit_per_min: Optional[int] = Field(default=None, gt=0, le=100_000)
    model_ids: list[int] = []


class AssignIn(Strict):
    plan_id: Optional[int] = None  # null removes the assignment
    user_id: Optional[int] = None
    team_id: Optional[int] = None


class CreditIn(Strict):
    user_id: int
    amount: Decimal = Field(gt=0)
    reason: Optional[str] = Field(default=None, max_length=300)
    expires_at: Optional[datetime] = None


class LimitIn(Strict):
    user_id: int
    period: PeriodName
    amount: Optional[Decimal] = Field(default=None, gt=0)  # null removes the limit
    action: Action = "block"
    alert_thresholds: Optional[list[int]] = None


class BudgetIn(Strict):
    monthly_budget: Optional[Decimal] = Field(default=None, gt=0)
    budget_action: Action = "notify"
    alert_thresholds: list[int] = Field(default=[50, 80, 100], min_length=1, max_length=8)
    anomaly_multiplier: Decimal = Field(default=Decimal("3"), gt=1, le=100)
    default_rate_limit: int = Field(default=60, gt=0, le=100_000)


class KeyCreate(Strict):
    label: str = Field(min_length=1, max_length=100)


class ScheduleIn(Strict):
    recipients: list[EmailStr] = Field(min_length=1, max_length=20)
    day_of_month: int = Field(default=1, ge=1, le=28)
