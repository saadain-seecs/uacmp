from __future__ import annotations
from datetime import datetime, timedelta
from decimal import Decimal
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo
from ..db import get_db, utcnow
from ..deps import ApiError, admin, org_of, staff
from ..models import DailyUsageSummary, Model, ModelPrice, ProviderKey, UsageRecord, User, UserModelAccess
from ..providers import registry
from ..providers.base import ProviderError
from ..schemas import ModelAccessIn, ModelCreate, ModelPatch, PriceIn, ProviderKeyIn, ProviderKeyReplace, RecalcIn
from ..security import vault
from ..services import audit
from ..services.costs import compute_cost, day_bounds_utc, prices, price_for

router = APIRouter(prefix="/api/v1", tags=["Providers, models and prices"])


def _key_out(k: ProviderKey) -> dict:
    return {"id": k.id, "provider": k.provider, "masked_key": "\u2022" * 8 + k.key_last4, "status": k.status,
            "created_at": k.created_at, "updated_at": k.updated_at}


def _price_out(p: ModelPrice | None) -> dict | None:
    return None if p is None else {"id": p.id, "input_price": p.input_price, "output_price": p.output_price,
                                   "unit_tokens": p.unit_tokens, "currency": p.currency, "effective_from": p.effective_from}


@router.get("/provider-keys")
def list_keys(me: User = Depends(admin), db: Session = Depends(get_db)):
    return {"items": [_key_out(k) for k in db.scalars(select(ProviderKey).where(
        ProviderKey.org_id == me.org_id, ProviderKey.status != "removed").order_by(ProviderKey.provider))]}


def _store(db: Session, me: User, provider: str, raw: str, existing: ProviderKey | None, action: str) -> ProviderKey:
    raw = raw.strip()
    if existing:
        existing.encrypted_key = vault.encrypt(raw); existing.key_last4 = raw[-4:]; existing.status = "active"
        existing.updated_at = utcnow(); k = existing
    else:
        k = ProviderKey(org_id=me.org_id, provider=provider, encrypted_key=vault.encrypt(raw), key_last4=raw[-4:])
        db.add(k)
    db.flush()
    audit.add(db, me.org_id, me.id, action, "provider_key", k.id, {"provider": provider, "last4": raw[-4:]})   # never the key itself
    db.commit()
    return k


@router.post("/provider-keys", status_code=201)
def add_key(body: ProviderKeyIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    ex = db.scalar(select(ProviderKey).where(ProviderKey.org_id == me.org_id, ProviderKey.provider == body.provider,
                                             ProviderKey.status != "removed"))
    if ex: raise ApiError(409, "conflict", f"A {body.provider} key is already stored. Replace it instead.")
    return _key_out(_store(db, me, body.provider, body.api_key, None, "provider_key.add"))


@router.put("/provider-keys/{kid}")
def replace_key(kid: int, body: ProviderKeyReplace, me: User = Depends(admin), db: Session = Depends(get_db)):
    k = db.get(ProviderKey, kid)
    if not k or k.org_id != me.org_id: raise ApiError(404, "not_found", "The key does not exist.")
    return _key_out(_store(db, me, k.provider, body.api_key, k, "provider_key.replace"))


@router.delete("/provider-keys/{kid}", status_code=204)
def delete_key(kid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    k = db.get(ProviderKey, kid)
    if not k or k.org_id != me.org_id: raise ApiError(404, "not_found", "The key does not exist.")
    k.status = "removed"; k.encrypted_key = ""; k.key_last4 = ""
    audit.add(db, me.org_id, me.id, "provider_key.delete", "provider_key", k.id, {"provider": k.provider}); db.commit()


@router.post("/provider-keys/{kid}/test")
async def test_key(kid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    k = db.get(ProviderKey, kid)
    if not k or k.org_id != me.org_id or k.status == "removed": raise ApiError(404, "not_found", "The key does not exist.")
    api_key = vault.decrypt(k.encrypted_key); provider = k.provider
    try:
        ok = await registry.get(provider, api_key).test_connection(api_key)
        detail = "Connected." if ok else "The provider rejected this key."
    except ProviderError as e:
        ok, detail = False, e.message
    k.status = "active" if ok else "invalid"; db.commit()
    return {"ok": ok, "detail": detail, "status": k.status}


@router.get("/models")
def list_models(me: User = Depends(staff), db: Session = Depends(get_db)):
    now = utcnow(); out = []
    keys = {k.provider for k in db.scalars(select(ProviderKey).where(ProviderKey.org_id == me.org_id, ProviderKey.status == "active"))}
    for m in db.scalars(select(Model).where(Model.org_id == me.org_id).order_by(Model.provider, Model.model_name)):
        hist = list(db.scalars(select(ModelPrice).where(ModelPrice.model_id == m.id).order_by(ModelPrice.effective_from.desc())))
        cur = next((p for p in hist if p.effective_from <= now), None)
        out.append({"id": m.id, "provider": m.provider, "model_name": m.model_name, "enabled": m.enabled,
                    "has_key": m.provider in keys, "price": _price_out(cur), "price_history": [_price_out(p) for p in hist]})
    return {"items": out}


@router.post("/models", status_code=201)
def create_model(body: ModelCreate, me: User = Depends(admin), db: Session = Depends(get_db)):
    if db.scalar(select(Model.id).where(Model.org_id == me.org_id, Model.provider == body.provider, Model.model_name == body.model_name)):
        raise ApiError(409, "conflict", "This model is already in the catalogue.")
    org = org_of(db, me)
    m = Model(org_id=me.org_id, provider=body.provider, model_name=body.model_name, enabled=False); db.add(m); db.flush()
    db.add(ModelPrice(model_id=m.id, input_price=body.input_price, output_price=body.output_price,
                      unit_tokens=body.unit_tokens, currency=org.currency, effective_from=utcnow() - timedelta(seconds=1)))
    audit.add(db, me.org_id, me.id, "model.create", "model", m.id, {"model": body.model_name}); db.commit()
    return {"id": m.id}


@router.patch("/models/{mid}")
def toggle_model(mid: int, body: ModelPatch, me: User = Depends(admin), db: Session = Depends(get_db)):
    m = db.get(Model, mid)
    if not m or m.org_id != me.org_id: raise ApiError(404, "not_found", "The model does not exist.")
    m.enabled = body.enabled
    audit.add(db, me.org_id, me.id, "model.enable" if body.enabled else "model.disable", "model", m.id, {"model": m.model_name}); db.commit()
    return {"id": m.id, "enabled": m.enabled}


@router.post("/models/{mid}/prices", status_code=201)
def add_price(mid: int, body: PriceIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    m = db.get(Model, mid)
    if not m or m.org_id != me.org_id: raise ApiError(404, "not_found", "The model does not exist.")
    org = org_of(db, me)
    eff = body.effective_from or utcnow()
    if eff.tzinfo is None: eff = eff.replace(tzinfo=ZoneInfo(org.timezone))
    p = ModelPrice(model_id=m.id, input_price=body.input_price, output_price=body.output_price,
                   unit_tokens=body.unit_tokens, currency=org.currency, effective_from=eff)
    db.add(p); db.flush()
    audit.add(db, me.org_id, me.id, "price.create", "model", m.id,
              {"model": m.model_name, "input": str(body.input_price), "output": str(body.output_price), "effective_from": eff.isoformat()})
    db.commit(); prices.clear(m.id)       # past records keep the price they were charged at (FR-PRV-04)
    return _price_out(p)


@router.post("/models/recalculate")
def recalculate(body: RecalcIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    """Re-price a date range with the prices now on file. Explicit admin action, audited (FR-PRC-05)."""
    m = db.get(Model, body.model_id)
    if not m or m.org_id != me.org_id: raise ApiError(404, "not_found", "The model does not exist.")
    org = org_of(db, me)
    s, _ = day_bounds_utc(body.start, org.timezone); _, e = day_bounds_utc(body.end, org.timezone)
    prices.clear(m.id)
    changed = 0; delta = Decimal(0)
    rows = db.scalars(select(UsageRecord).where(UsageRecord.model_id == m.id, UsageRecord.status == "success",
                                                 UsageRecord.requested_at >= s, UsageRecord.requested_at < e)).all()
    for r in rows:
        p = price_for(db, m.id, r.requested_at)
        new = compute_cost(r.input_tokens or 0, r.output_tokens or 0, p)
        if new != r.cost: delta += new - Decimal(r.cost); r.cost = new; r.price_id = p.id; changed += 1
    db.flush()
    from ..services.rebuild import rebuild_range
    rebuild_range(db, org, s, e)
    audit.add(db, me.org_id, me.id, "price.recalculate", "model", m.id,
              {"from": str(body.start), "to": str(body.end), "records": changed, "delta": str(delta)})
    db.commit()
    return {"records_changed": changed, "cost_delta": delta}


@router.put("/users/{uid}/model-access")
def set_access(uid: int, body: ModelAccessIn, me: User = Depends(admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.org_id != me.org_id: raise ApiError(404, "not_found", "The user does not exist.")
    for row in db.scalars(select(UserModelAccess).where(UserModelAccess.user_id == uid)): db.delete(row)
    db.flush()
    for mid in set(body.denied_model_ids):
        db.add(UserModelAccess(user_id=uid, model_id=mid, allowed=False))
    audit.add(db, me.org_id, me.id, "user.model_access", "user", uid, {"denied": sorted(set(body.denied_model_ids))}); db.commit()
    return {"denied_model_ids": sorted(set(body.denied_model_ids))}


@router.get("/users/{uid}/model-access")
def get_access(uid: int, me: User = Depends(admin), db: Session = Depends(get_db)):
    return {"denied_model_ids": [a.model_id for a in db.scalars(select(UserModelAccess).where(
        UserModelAccess.user_id == uid, UserModelAccess.allowed.is_(False)))]}
