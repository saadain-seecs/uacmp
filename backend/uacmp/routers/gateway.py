from __future__ import annotations
from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db, utcnow
from ..deps import ApiError, admin, current_user
from ..models import GatewayKey, Model, ModelPrice, ProviderKey, User, UserModelAccess
from ..schemas import ChatRequest, KeyCreate
from ..security import new_gateway_key
from ..services import audit, gateway
from ..services.gateway import Auth, GatewayError
from ..services.limits import plan_for
from ..models import PlanModel

router = APIRouter(tags=["Gateway"])


def _bearer(authorization: str | None, x_api_key: str | None) -> str:
    if authorization and authorization.lower().startswith("bearer "): return authorization[7:].strip()
    if x_api_key: return x_api_key.strip()
    raise GatewayError(401, "invalid_key", "Send your gateway key as 'Authorization: Bearer uacmp_...'.")


async def _run(auth: Auth, body: ChatRequest):
    if body.stream:
        gen = await gateway.open_stream(auth, body)
        return StreamingResponse(gen, media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    return await gateway.chat(auth, body)


@router.post("/v1/gateway/chat")
async def gateway_chat(body: ChatRequest, authorization: str | None = Header(default=None), x_api_key: str | None = Header(default=None)):
    return await _run(Auth(raw_key=_bearer(authorization, x_api_key)), body)


def _catalogue(db: Session, user: User) -> list[dict]:
    plan = plan_for(db, user.id, user.team_id)
    plan_ids = set(db.scalars(select(PlanModel.model_id).where(PlanModel.plan_id == plan.id))) if plan else set()
    denied = {a.model_id for a in db.scalars(select(UserModelAccess).where(UserModelAccess.user_id == user.id, UserModelAccess.allowed.is_(False)))}
    keys = {k.provider for k in db.scalars(select(ProviderKey).where(ProviderKey.org_id == user.org_id, ProviderKey.status == "active"))}
    now = utcnow(); out = []
    for m in db.scalars(select(Model).where(Model.org_id == user.org_id, Model.enabled.is_(True)).order_by(Model.provider, Model.model_name)):
        if m.id in denied or (plan_ids and m.id not in plan_ids) or m.provider not in keys: continue
        p = next((p for p in db.scalars(select(ModelPrice).where(ModelPrice.model_id == m.id).order_by(ModelPrice.effective_from.desc())) if p.effective_from <= now), None)
        out.append({"provider": m.provider, "model": m.model_name,
                    "price": None if p is None else {"input": p.input_price, "output": p.output_price, "unit_tokens": p.unit_tokens, "currency": p.currency}})
    return out


@router.get("/v1/gateway/models")
def gateway_models(authorization: str | None = Header(default=None), x_api_key: str | None = Header(default=None), db: Session = Depends(get_db)):
    from ..security import sha256
    raw = _bearer(authorization, x_api_key)
    k = db.scalar(select(GatewayKey).where(GatewayKey.key_hash == sha256(raw)))
    if not k or k.status != "active": raise GatewayError(401, "invalid_key", "The gateway key is missing, unknown or revoked.")
    u = db.get(User, k.user_id)
    if u.status != "active": raise GatewayError(403, "user_deactivated", "This account is deactivated.")
    return {"items": _catalogue(db, u)}


# ---- playground (signed-in users, same pipeline, no gateway key)
@router.get("/api/v1/playground/models")
def playground_models(me: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"items": _catalogue(db, me)}


@router.post("/api/v1/playground/chat")
async def playground_chat(body: ChatRequest, me: User = Depends(current_user)):
    return await _run(Auth(user_id=me.id, source="playground"), body)


# ---- gateway keys
def _gk(k: GatewayKey, owner: str | None = None) -> dict:
    return {"id": k.id, "label": k.label, "prefix": k.key_prefix, "status": k.status, "created_at": k.created_at,
            "last_used_at": k.last_used_at, **({"user_id": k.user_id, "user_name": owner} if owner is not None else {})}


@router.get("/api/v1/my/gateway-keys")
def my_keys(me: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"items": [_gk(k) for k in db.scalars(select(GatewayKey).where(GatewayKey.user_id == me.id).order_by(GatewayKey.created_at.desc()))]}


@router.post("/api/v1/my/gateway-keys", status_code=201)
def create_key(body: KeyCreate, me: User = Depends(current_user), db: Session = Depends(get_db)):
    n = len(list(db.scalars(select(GatewayKey.id).where(GatewayKey.user_id == me.id, GatewayKey.status == "active"))))
    if n >= 10: raise ApiError(409, "conflict", "You can hold at most 10 active keys. Revoke one first.")
    raw, prefix, h = new_gateway_key()
    k = GatewayKey(user_id=me.id, label=body.label.strip(), key_prefix=prefix, key_hash=h); db.add(k); db.flush()
    audit.add(db, me.org_id, me.id, "gateway_key.create", "gateway_key", k.id, {"label": k.label}); db.commit()
    return {**_gk(k), "key": raw}   # the only time the full key is shown


@router.delete("/api/v1/my/gateway-keys/{kid}", status_code=204)
def revoke_mine(kid: int, me: User = Depends(current_user), db: Session = Depends(get_db)):
    k = db.get(GatewayKey, kid)
    if not k or k.user_id != me.id: raise ApiError(404, "not_found", "The key does not exist.")
    k.status = "revoked"; audit.add(db, me.org_id, me.id, "gateway_key.revoke", "gateway_key", k.id, {"label": k.label}); db.commit()


@router.get("/api/v1/gateway-keys")
def all_keys(me: User = Depends(admin), db: Session = Depends(get_db)):
    names = {u.id: u.name for u in db.scalars(select(User).where(User.org_id == me.org_id))}
    return {"items": [_gk(k, names[k.user_id]) for k in db.scalars(select(GatewayKey).order_by(GatewayKey.created_at.desc())) if k.user_id in names]}


@router.delete("/api/v1/gateway-keys/{kid}", status_code=204)
def admin_revoke(kid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    k = db.get(GatewayKey, kid)
    if not k: raise ApiError(404, "not_found", "The key does not exist.")
    k.status = "revoked"; audit.add(db, me.org_id, me.id, "gateway_key.revoke", "gateway_key", k.id, {"label": k.label, "by_admin": True}); db.commit()
