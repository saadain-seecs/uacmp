from datetime import timedelta
from sqlalchemy import select
import pytest
from uacmp.db import SessionLocal, utcnow
from uacmp.models import *  # noqa
from .conftest import BODY, PW, auth, login


def test_login_success_and_generic_failures(env):
    c = env["client"]
    r = login(c); assert r.status_code == 200 and r.json()["user"]["role"] == "administrator" and "password" not in r.text
    bad = [login(c, "admin", "wrong"), login(c, "nobody")]
    assert [b.status_code for b in bad] == [401, 401] and bad[0].json()["error"]["message"] == bad[1].json()["error"]["message"]


def test_lockout_after_five_failures_then_correct_password_still_refused(env):
    c = env["client"]
    for _ in range(5): assert login(c, "bob", "nope").status_code == 401
    r = login(c, "bob"); assert r.status_code == 423 and r.json()["error"]["code"] == "account_locked"
    with SessionLocal() as db:
        u = db.get(User, env["ids"]["bob"]); u.locked_until = utcnow() - timedelta(seconds=1); db.commit()
    assert login(c, "bob").status_code == 200


def test_roles_are_enforced_on_every_admin_route(env):
    c = env["client"]; member = auth(c, "ann"); viewer = auth(c, "vic")
    for method, path in [("get", "/api/v1/users"), ("get", "/api/v1/provider-keys"), ("get", "/api/v1/audit-log"), ("get", "/api/v1/credits"), ("get", "/api/v1/gateway-keys")]:
        assert getattr(c, method)(path, headers=member).status_code == 403, path
        assert getattr(c, method)(path, headers=viewer).status_code == 403, path
    for path in ("/api/v1/dashboard/summary", "/api/v1/usage", "/api/v1/reports/monthly"):
        assert c.get(path, headers=member).status_code == 403
        assert c.get(path, headers=viewer).status_code == 200
    assert c.post("/api/v1/teams", json={"name": "x"}, headers=viewer).status_code == 403
    assert c.get("/api/v1/users").status_code == 401


def test_member_sees_only_their_own_usage(env):
    c = env["client"]
    for who in ("ann", "bob"):
        c.post("/v1/gateway/chat", json=BODY, headers={"Authorization": "Bearer " + env["keys"][who]})
    items = c.get("/api/v1/my/usage", headers=auth(c, "ann")).json()["items"]
    assert len(items) == 1 and items[0]["user_id"] == env["ids"]["ann"]
    assert len(c.get("/api/v1/usage", headers=auth(c)).json()["items"]) == 2


def test_provider_keys_are_masked_encrypted_and_never_audited_in_clear(env):
    c = env["client"]; h = auth(c)
    r = c.post("/api/v1/provider-keys", json={"provider": "gemini", "api_key": "mock-super-secret-ABCD"}, headers=h); assert r.status_code == 201
    assert "super-secret" not in r.text and r.json()["masked_key"].endswith("ABCD")
    assert "super-secret" not in c.get("/api/v1/provider-keys", headers=h).text
    assert c.post("/api/v1/provider-keys", json={"provider": "gemini", "api_key": "mock-another-key-1"}, headers=h).status_code == 409
    with SessionLocal() as db:
        assert "super-secret" not in db.scalar(select(ProviderKey).where(ProviderKey.provider == "gemini")).encrypted_key
        assert "super-secret" not in str([a.details for a in db.scalars(select(AuditLog))])
    assert c.post(f"/api/v1/provider-keys/{r.json()['id']}/test", headers=h).json()["ok"] is True


def test_gateway_key_is_shown_once_and_stored_hashed(env):
    c = env["client"]; h = auth(c, "ann")
    k = c.post("/api/v1/my/gateway-keys", json={"label": "laptop"}, headers=h).json()
    assert k["key"].startswith("uacmp_") and "key" not in c.get("/api/v1/my/gateway-keys", headers=h).json()["items"][0]
    with SessionLocal() as db: assert all(k["key"] not in g.key_hash for g in db.scalars(select(GatewayKey)))
    assert c.post("/v1/gateway/chat", json=BODY, headers={"Authorization": "Bearer " + k["key"]}).status_code == 200
    assert c.delete(f"/api/v1/my/gateway-keys/{k['id']}", headers=h).status_code == 204
    assert c.post("/v1/gateway/chat", json=BODY, headers={"Authorization": "Bearer " + k["key"]}).status_code == 401


def test_user_lifecycle_and_last_admin_protection(env):
    c = env["client"]; h = auth(c)
    r = c.post("/api/v1/users", json={"name": "New Person", "email": "new@t.io", "role": "member"}, headers=h); assert r.status_code == 201 and r.json()["temporary_password"]
    assert c.post("/api/v1/users", json={"name": "Dup", "email": "NEW@t.io"}, headers=h).status_code == 409
    assert c.patch(f"/api/v1/users/{env['ids']['admin']}", json={"role": "member"}, headers=h).status_code == 409
    assert c.post(f"/api/v1/users/{env['ids']['admin']}/deactivate", headers=h).status_code == 409
    assert login(c, "ann").status_code == 200
    c.post(f"/api/v1/users/{env['ids']['ann']}/deactivate", headers=h)
    assert login(c, "ann").status_code == 401
    assert c.get("/api/v1/auth/me", headers={"Authorization": "Bearer x"}).status_code == 401


def test_password_reset_flow_is_single_use_and_does_not_reveal_accounts(env, caplog):
    import logging, re
    c = env["client"]
    with caplog.at_level(logging.WARNING, logger="uacmp.auth"):
        a = c.post("/api/v1/auth/password-reset/request", json={"email": "ann@t.io"}); b = c.post("/api/v1/auth/password-reset/request", json={"email": "ghost@t.io"})
    assert a.status_code == b.status_code == 202 and a.json() == b.json()
    token = re.search(r"token=(\S+)", caplog.text).group(1)
    assert c.post("/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": "A-brand-new-pass-1"}).status_code == 200
    assert c.post("/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": "Another-pass-22"}).status_code == 422
    assert login(c, "ann", "A-brand-new-pass-1").status_code == 200


def test_audit_log_records_admin_changes_and_cannot_be_modified(env):
    c = env["client"]; h = auth(c)
    c.post("/api/v1/teams", json={"name": "Growth"}, headers=h)
    items = c.get("/api/v1/audit-log", headers=h).json()["items"]; assert items[0]["action"] == "team.create" and items[0]["actor_name"] == "Admin"
    with SessionLocal() as db:
        row = db.scalar(select(AuditLog))
        row.action = "tampered"
        with pytest.raises(PermissionError): db.flush()
        db.rollback()
        db.delete(db.scalar(select(AuditLog)))
        with pytest.raises(PermissionError): db.flush()
        db.rollback()


def test_dashboard_numbers_add_up(env):
    c = env["client"]
    for _ in range(3): c.post("/v1/gateway/chat", json=BODY, headers={"Authorization": "Bearer " + env["keys"]["ann"]})
    h = auth(c); s = c.get("/api/v1/dashboard/summary", headers=h).json()
    by = c.get("/api/v1/dashboard/by-user", headers=h).json()["items"]
    ts = c.get("/api/v1/dashboard/timeseries", headers=h).json()
    assert s["requests"] == 3 and round(sum(i["cost"] for i in by), 8) == round(s["cost"], 8) == round(sum(ts["total"]), 8)
    csv = c.get("/api/v1/reports/monthly?format=csv", headers=h); assert csv.status_code == 200 and "estimates" in csv.text
    assert c.get("/api/v1/reports/monthly?format=pdf", headers=h).content.startswith(b"%PDF")


def test_recalculate_reprices_history_and_rebuilds_totals(env):
    c = env["client"]; h = auth(c); mid = env["ids"]["model"]
    r = c.post("/v1/gateway/chat", json=BODY, headers={"Authorization": "Bearer " + env["keys"]["ann"]}).json()
    back = (utcnow() - timedelta(hours=1)).isoformat()     # a corrected price that should have applied earlier
    c.post(f"/api/v1/models/{mid}/prices", json={"input_price": "3", "output_price": "12", "effective_from": back}, headers=h)
    day = utcnow().date().isoformat()
    out = c.post("/api/v1/models/recalculate", json={"model_id": mid, "from": day, "to": day}, headers=h).json()
    assert out["records_changed"] == 1 and out["cost_delta"] > 0
    s = c.get("/api/v1/dashboard/summary", headers=h).json()
    assert round(s["cost"], 8) == round(float(r["cost"]["amount"]) + out["cost_delta"], 8)


def test_anomaly_detection(env):
    from uacmp.services import alerts
    from datetime import date
    today = utcnow().date()
    with SessionLocal() as db:
        db.add(Organization.__table__.select().limit(0).subquery().alias()) if False else None
        mid = env["ids"]["model"]; ann = env["ids"]["ann"]
        for i in range(1, 8): db.add(DailyUsageSummary(day=today - timedelta(days=i), user_id=ann, model_id=mid, request_count=1, input_tokens=1, output_tokens=1, cost=1))
        db.add(DailyUsageSummary(day=today, user_id=ann, model_id=mid, request_count=9, input_tokens=1, output_tokens=1, cost=20)); db.commit()
        made = alerts.check_anomalies(db); assert len(made) == 1 and made[0].kind == "anomaly"
        assert alerts.check_anomalies(db) == []
