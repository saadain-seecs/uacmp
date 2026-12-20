from datetime import timedelta
from decimal import Decimal
from sqlalchemy import select
from uacmp.db import SessionLocal, utcnow
from uacmp.models import *  # noqa
from .conftest import BODY, auth


def gh(env, who="ann"): return {"Authorization": "Bearer " + env["keys"][who]}


def post(env, body=None, who="ann"):
    return env["client"].post("/v1/gateway/chat", json=body or BODY, headers=gh(env, who))


def test_success_records_usage_cost_and_counters(env):
    r = post(env); assert r.status_code == 200, r.text
    j = r.json(); u = j["usage"]
    assert j["content"] and u["total_tokens"] == u["input_tokens"] + u["output_tokens"]
    expected = (Decimal(u["input_tokens"]) * Decimal("0.15") + Decimal(u["output_tokens"]) * Decimal("0.60")) / 1_000_000
    assert Decimal(j["cost"]["amount"]) == expected.quantize(Decimal("0.00000001"))
    with SessionLocal() as db:
        rec = db.scalar(select(UsageRecord).where(UsageRecord.request_id == j["request_id"]))
        assert rec.status == "success" and rec.cost == Decimal(j["cost"]["amount"]) and rec.price_id
        assert db.scalar(select(DailyUsageSummary)).request_count == 1
        assert {c.period for c in db.scalars(select(SpendCounter).where(SpendCounter.scope == "user"))} == {"day", "week", "month"}


def test_unknown_or_revoked_key_is_401_and_not_recorded(env):
    c = env["client"]
    r = c.post("/v1/gateway/chat", json=BODY, headers={"Authorization": "Bearer uacmp_nope"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_key"
    with SessionLocal() as db: assert db.scalar(select(UsageRecord)) is None
    h = auth(c); kid = next(k["id"] for k in c.get("/api/v1/gateway-keys", headers=h).json()["items"] if k["user_name"] == "Ann")
    assert c.delete(f"/api/v1/gateway-keys/{kid}", headers=h).status_code == 204
    assert post(env, who="ann").status_code == 401


def test_deactivated_user_is_refused_and_recorded(env):
    c = env["client"]; h = auth(c)
    assert c.post(f"/api/v1/users/{env['ids']['ann']}/deactivate", headers=h).status_code == 200
    r = post(env); assert r.status_code == 403 and r.json()["error"]["code"] == "user_deactivated"
    with SessionLocal() as db:
        rec = db.scalar(select(UsageRecord)); assert rec.status == "refused" and rec.cost == 0


def test_disabled_model_and_user_exception(env):
    c = env["client"]; h = auth(c); ids = env["ids"]
    r = c.put(f"/api/v1/users/{ids['ann']}/model-access", json={"denied_model_ids": [ids["model"]]}, headers=h); assert r.status_code == 200
    assert post(env).json()["error"]["code"] == "model_disabled"
    assert post(env, who="bob").status_code == 200           # other users unaffected
    c.patch(f"/api/v1/models/{ids['model2']}", json={"enabled": False}, headers=h)
    assert post(env, {**BODY, "model": "gpt-4o"}, who="bob").json()["error"]["code"] == "model_disabled"


def test_validation_and_unknown_model(env):
    assert post(env, {**BODY, "messages": []}).status_code == 400
    assert post(env, {**BODY, "model": "does-not-exist"}).json()["error"]["code"] == "invalid_request"
    assert post(env, {**BODY, "provider": "nobody"}).status_code == 400


def test_spending_limit_blocks_after_crossing_but_allows_the_crossing_request(env):
    c = env["client"]; h = auth(c)
    c.put("/api/v1/limits", json={"user_id": env["ids"]["ann"], "period": "day", "amount": "0.000001", "action": "block"}, headers=h)
    first = post(env); assert first.status_code == 200          # the request that crosses the limit still completes (soft limit)
    second = post(env); assert second.status_code == 402 and second.json()["error"]["code"] == "spending_limit_reached"
    assert post(env, who="bob").status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(UsageRecord).where(UsageRecord.status == "refused")).cost == 0


def test_notify_only_limit_never_refuses_and_raises_alerts_once(env):
    c = env["client"]; h = auth(c)
    c.put("/api/v1/limits", json={"user_id": env["ids"]["ann"], "period": "day", "amount": "0.000001", "action": "notify"}, headers=h)
    for _ in range(3): assert post(env).status_code == 200
    from uacmp.services import alerts
    with SessionLocal() as db:
        alerts.check_thresholds(db, env["ids"]["ann"], None); alerts.check_thresholds(db, env["ids"]["ann"], None)
        found = list(db.scalars(select(Alert).where(Alert.user_id == env["ids"]["ann"])))
    assert sorted(a.threshold for a in found) == [50, 80, 100]     # each threshold once, however often we check


def test_plan_allowance_and_credit(env):
    c = env["client"]; h = auth(c); ids = env["ids"]
    plan = c.post("/api/v1/plans", json={"name": "Tiny", "allowance": "0.00001", "period": "month", "model_ids": []}, headers=h).json()
    c.put("/api/v1/plan-assignments", json={"plan_id": plan["id"], "user_id": ids["ann"]}, headers=h)
    assert post(env).status_code == 200
    r = post(env); assert r.status_code == 402 and r.json()["error"]["code"] == "credit_exhausted"
    assert c.post("/api/v1/credits", json={"user_id": ids["ann"], "amount": "5"}, headers=h).status_code == 201
    assert post(env).status_code == 200


def test_plan_model_restriction(env):
    c = env["client"]; h = auth(c); ids = env["ids"]
    plan = c.post("/api/v1/plans", json={"name": "Mini only", "model_ids": [ids["model"]]}, headers=h).json()
    c.put("/api/v1/plan-assignments", json={"plan_id": plan["id"], "user_id": ids["ann"]}, headers=h)
    assert post(env, {**BODY, "model": "gpt-4o"}).json()["error"]["code"] == "model_disabled"
    assert post(env).status_code == 200


def test_rate_limit_returns_429_with_retry_after(env):
    c = env["client"]; h = auth(c)
    plan = c.post("/api/v1/plans", json={"name": "Slow", "rate_limit_per_min": 2}, headers=h).json()
    c.put("/api/v1/plan-assignments", json={"plan_id": plan["id"], "user_id": env["ids"]["ann"]}, headers=h)
    assert [post(env).status_code for _ in range(2)] == [200, 200]
    r = post(env); assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_provider_failure_is_502_recorded_with_zero_cost_and_no_spend(env):
    r = post(env, {**BODY, "messages": [{"role": "user", "content": "__fail__"}]})
    assert r.status_code == 502 and r.json()["error"]["code"] == "provider_error"
    with SessionLocal() as db:
        assert db.scalar(select(UsageRecord)).status == "provider_error"
        assert db.scalar(select(SpendCounter)) is None


def test_streaming_ends_with_usage_cost_and_done_and_is_recorded(env):
    r = post(env, {**BODY, "stream": True}); assert r.status_code == 200
    events = [l[6:] for l in r.text.splitlines() if l.startswith("data: ")]
    assert events[-1] == "[DONE]" and '"delta"' in events[0]
    import json; final = json.loads(events[-2]); assert final["cost"]["amount"] and final["usage"]["total_tokens"] > 0
    with SessionLocal() as db: assert db.scalar(select(UsageRecord).where(UsageRecord.request_id == final["request_id"])).status == "success"


def test_price_change_applies_only_to_later_requests(env):
    c = env["client"]; h = auth(c); mid = env["ids"]["model"]
    a = post(env).json()
    c.post(f"/api/v1/models/{mid}/prices", json={"input_price": "1", "output_price": "4"}, headers=h)
    b = post(env).json()
    assert Decimal(b["cost"]["amount"]) / Decimal(b["usage"]["output_tokens"] + b["usage"]["input_tokens"]) > Decimal(a["cost"]["amount"]) / Decimal(a["usage"]["output_tokens"] + a["usage"]["input_tokens"])
    with SessionLocal() as db:
        recs = list(db.scalars(select(UsageRecord).order_by(UsageRecord.id))); assert recs[0].price_id != recs[1].price_id


def test_usage_write_failure_spools_and_replays(env, monkeypatch):
    from uacmp.services import recorder
    monkeypatch.setattr(recorder, "save_entry", lambda *a, **k: (_ for _ in ()).throw(recorder.OperationalError("x", {}, Exception("db down"))))
    monkeypatch.setattr(recorder.time, "sleep", lambda s: None)
    j = post(env).json(); assert "cost" in j                                # the caller still gets the answer
    with SessionLocal() as db: assert db.scalar(select(UsageRecord)) is None
    monkeypatch.undo()
    assert recorder.replay_spool() == 1 and recorder.replay_spool() == 0
    with SessionLocal() as db: assert db.scalar(select(UsageRecord)).request_id == j["request_id"]


def test_playground_uses_same_pipeline_and_is_tagged(env):
    c = env["client"]; h = auth(c, "ann")
    r = c.post("/api/v1/playground/chat", json=BODY, headers=h); assert r.status_code == 200
    with SessionLocal() as db: assert db.scalar(select(UsageRecord)).source == "playground"
