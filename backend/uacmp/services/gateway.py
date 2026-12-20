from __future__ import annotations
import asyncio, json, uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import AsyncIterator, Optional
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool
from ..config import settings
from ..db import session_scope, utcnow
from ..models import GatewayKey, Model, Organization, ProviderKey, User
from ..providers import registry
from ..providers.base import ProviderError, TokenUsage, estimate_usage
from ..schemas import ChatRequest
from ..security import sha256, vault
from . import alerts
from .costs import compute_cost, price_for
from .limits import Refusal, UserContext, authorize, check_limits, plan_for, rate_limiter
from .recorder import UsageEntry, record_with_retry

_tasks: set = set()


class GatewayError(Exception):
    def __init__(self, status: int, code: str, message: str, request_id: str | None = None, headers: dict | None = None):
        super().__init__(message); self.status = status; self.code = code; self.message = message
        self.request_id = request_id; self.headers = headers or {}


@dataclass
class Auth:
    raw_key: Optional[str] = None      # gateway callers
    user_id: Optional[int] = None      # signed-in users in the playground
    source: str = "gateway"


@dataclass
class Prepared:
    ctx: UserContext
    model: Model
    org: Organization
    api_key: str
    request_id: str
    t0: object


def _entry(p_or_ctx, *, request_id, model_id, t0, status, error_code=None, usage=None, cost=0, price_id=None,
           latency=None, req=None, source="gateway") -> UsageEntry:
    ctx = p_or_ctx
    return UsageEntry(request_id=request_id, org_id=ctx.org_id, user_id=ctx.user_id, gateway_key_id=ctx.gateway_key_id,
                      model_id=model_id, requested_at=t0, status=status, error_code=error_code,
                      input_tokens=usage.input_tokens if usage else None, output_tokens=usage.output_tokens if usage else None,
                      cost=cost, price_id=price_id, latency_ms=latency, is_estimated=bool(usage and usage.estimated),
                      project_tag=req.project_tag if req else None, source=source)


def prepare(auth: Auth, req: ChatRequest) -> Prepared:
    """Authenticate, authorize, rate limit and check limits. Refusals are recorded, then raised (SDS 4.5.1)."""
    t0 = utcnow(); request_id = str(uuid.uuid4())
    with session_scope() as db:
        if auth.raw_key is not None:
            key = db.scalar(select(GatewayKey).where(GatewayKey.key_hash == sha256(auth.raw_key)))
            if key is None or key.status != "active":
                raise GatewayError(401, "invalid_key", "The gateway key is missing, unknown or revoked.", request_id)
            user = db.get(User, key.user_id)
            if key.last_used_at is None or t0 - key.last_used_at > timedelta(minutes=1): key.last_used_at = t0
            key_id = key.id
        else:
            user = db.get(User, auth.user_id); key_id = None
        ctx = UserContext(user.id, user.org_id, user.name, user.email, user.role, user.status, user.team_id, key_id)
        org = db.get(Organization, user.org_id)
        model = db.scalar(select(Model).where(Model.org_id == org.id, Model.provider == req.provider, Model.model_name == req.model))
        if model is None:
            raise GatewayError(400, "invalid_request", f"Unknown model {req.model} for {req.provider}.", request_id)
        plan = plan_for(db, user.id, user.team_id)
        try:
            authorize(db, ctx, model, plan)
            per_min = (plan.rate_limit_per_min if plan and plan.rate_limit_per_min else org.default_rate_limit)
            ok, retry = rate_limiter.allow(ctx.user_id, per_min)
            if not ok:
                raise Refusal(429, "rate_limit_exceeded", f"Too many requests. Retry after {retry} seconds.")
            check_limits(db, ctx, org, plan, t0)
        except Refusal as r:
            db.commit()
            record_with_retry(_entry(ctx, request_id=request_id, model_id=model.id, t0=t0, status="refused",
                                     error_code=r.code, req=req, source=auth.source))
            hdr = {"Retry-After": str(retry)} if r.status == 429 else {}
            raise GatewayError(r.status, r.code, r.message, request_id, hdr)
        pk = db.scalar(select(ProviderKey).where(ProviderKey.org_id == org.id, ProviderKey.provider == req.provider,
                                                 ProviderKey.status == "active"))
        if pk is None:
            db.commit()
            record_with_retry(_entry(ctx, request_id=request_id, model_id=model.id, t0=t0, status="provider_error",
                                     error_code="provider_error", req=req, source=auth.source))
            raise GatewayError(502, "provider_error", f"No active key is stored for {req.provider}. Ask an administrator to add one.", request_id)
        api_key = vault.decrypt(pk.encrypted_key)
        db.commit()
        return Prepared(ctx, model, org, api_key, request_id, t0)


def _fail(p: Prepared, req: ChatRequest, e: ProviderError, source: str) -> None:
    record_with_retry(_entry(p.ctx, request_id=p.request_id, model_id=p.model.id, t0=p.t0,
                             status="timeout" if e.code == "provider_timeout" else "provider_error",
                             error_code=e.code, req=req, source=source))


def _succeed(p: Prepared, req: ChatRequest, usage: TokenUsage, latency: int, source: str) -> dict:
    with session_scope() as db:
        price = price_for(db, p.model.id, p.t0)
        cost = compute_cost(usage.input_tokens, usage.output_tokens, price)
        price_id = price.id
    rid = record_with_retry(_entry(p.ctx, request_id=p.request_id, model_id=p.model.id, t0=p.t0, status="success",
                                   usage=usage, cost=cost, price_id=price_id, latency=latency, req=req, source=source))
    return {"cost": cost, "record_id": rid}


def _spawn_alerts(user_id: int, record_id) -> None:
    t = asyncio.create_task(run_in_threadpool(alerts.alert_job, user_id, record_id))
    _tasks.add(t); t.add_done_callback(_tasks.discard)


def _payload(p: Prepared, req: ChatRequest, content: str, finish: str, usage: TokenUsage, cost) -> dict:
    return {"id": "req_" + p.request_id.replace("-", "")[:12], "provider": req.provider, "model": req.model,
            "content": content, "finish_reason": finish,
            "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens, "total_tokens": usage.total_tokens},
            "cost": {"amount": str(cost), "currency": p.org.currency, "estimated": True},
            "request_id": p.request_id}


async def chat(auth: Auth, req: ChatRequest) -> dict:
    p = await run_in_threadpool(prepare, auth, req)
    adapter = registry.get(req.provider, p.api_key)
    try:
        result = await adapter.chat(req, req.model, p.api_key)
    except ProviderError as e:
        await run_in_threadpool(_fail, p, req, e, auth.source)
        raise GatewayError(e.status, e.code, e.message, p.request_id)
    usage = result.usage or estimate_usage(req.messages, result.content)
    done = await run_in_threadpool(_succeed, p, req, usage, result.latency_ms, auth.source)
    _spawn_alerts(p.ctx.user_id, done["record_id"])
    return _payload(p, req, result.content, result.finish_reason, usage, done["cost"])


async def open_stream(auth: Auth, req: ChatRequest) -> AsyncIterator[str]:
    """Refusals raise before any byte is sent; after that the stream carries Server-Sent Events."""
    p = await run_in_threadpool(prepare, auth, req)
    adapter = registry.get(req.provider, p.api_key)

    async def gen() -> AsyncIterator[str]:
        parts: list[str] = []; usage = None; finish = "stop"; import time; t0 = time.monotonic()
        try:
            async for ev in adapter.stream(req, req.model, p.api_key):
                if ev.delta:
                    parts.append(ev.delta); yield "data: " + json.dumps({"delta": ev.delta}) + "\n\n"
                if ev.done: usage = ev.usage; finish = ev.finish_reason or "stop"
        except ProviderError as e:
            await run_in_threadpool(_fail, p, req, e, auth.source)
            yield "data: " + json.dumps({"error": {"code": e.code, "message": e.message, "request_id": p.request_id}}) + "\n\n"
            return
        content = "".join(parts)
        usage = usage or estimate_usage(req.messages, content)
        done = await run_in_threadpool(_succeed, p, req, usage, int((time.monotonic() - t0) * 1000), auth.source)
        _spawn_alerts(p.ctx.user_id, done["record_id"])
        final = _payload(p, req, content, finish, usage, done["cost"]); final.pop("content")
        yield "data: " + json.dumps(final) + "\n\n"
        yield "data: [DONE]\n\n"
    return gen()
