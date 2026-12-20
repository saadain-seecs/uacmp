import os, tempfile
_d = tempfile.mkdtemp()
os.environ.setdefault("UACMP_DATABASE_URL", f"sqlite:///{_d}/test.db")
os.environ.update(UACMP_SCHEDULER="0", UACMP_MOCK_PROVIDERS="1",
                  UACMP_SPOOL_DIR=f"{_d}/spool", UACMP_JWT_SECRET="test-secret-test-secret-test-secret-123")
import pytest
from datetime import timedelta
from decimal import Decimal
from fastapi.testclient import TestClient
from uacmp.db import Base, SessionLocal, engine, utcnow
from uacmp.main import app, init_db
from uacmp.models import *  # noqa
from uacmp.security import hash_password, new_gateway_key, vault
from uacmp.services.costs import prices
from uacmp.services.limits import rate_limiter

PW = "Correct-Horse-9"


@pytest.fixture()
def env():
    Base.metadata.drop_all(engine); init_db(); prices.clear(); rate_limiter.reset()
    db = SessionLocal()
    org = Organization(name="Acme", currency="USD", timezone="UTC", monthly_budget=None); db.add(org); db.flush()
    team = Team(org_id=org.id, name="Core"); db.add(team); db.flush()
    mk = lambda n, r: User(org_id=org.id, name=n.title(), email=f"{n}@t.io", role=r, team_id=team.id, password_hash=hash_password(PW))
    users = {n: mk(n, r) for n, r in (("admin", "administrator"), ("ann", "member"), ("bob", "member"), ("vic", "viewer"))}
    db.add_all(users.values()); db.flush()
    db.add(ProviderKey(org_id=org.id, provider="openai", encrypted_key=vault.encrypt("mock-key-0000"), key_last4="0000"))
    m = Model(org_id=org.id, provider="openai", model_name="gpt-4o-mini", enabled=True)
    m2 = Model(org_id=org.id, provider="openai", model_name="gpt-4o", enabled=True); db.add_all([m, m2]); db.flush()
    db.add(ModelPrice(model_id=m.id, input_price=Decimal("0.15"), output_price=Decimal("0.60"), unit_tokens=1_000_000, currency="USD", effective_from=utcnow() - timedelta(days=30)))
    db.add(ModelPrice(model_id=m2.id, input_price=Decimal("2.50"), output_price=Decimal("10"), unit_tokens=1_000_000, currency="USD", effective_from=utcnow() - timedelta(days=30)))
    keys = {}
    for n in ("ann", "bob"):
        raw, prefix, h = new_gateway_key(); db.add(GatewayKey(user_id=users[n].id, label="t", key_prefix=prefix, key_hash=h)); keys[n] = raw
    db.commit()
    ids = {"org": org.id, "team": team.id, "model": m.id, "model2": m2.id, **{n: u.id for n, u in users.items()}}
    db.close()
    yield {"client": TestClient(app), "keys": keys, "ids": ids}


def login(c, who="admin", pw=PW):
    r = c.post("/api/v1/auth/login", json={"email": f"{who}@t.io", "password": pw}); return r


def auth(c, who="admin"):
    return {"Authorization": "Bearer " + login(c, who).json()["access_token"]}


BODY = {"provider": "openai", "model": "gpt-4o-mini", "messages": [{"role": "user", "content": "Summarise this"}]}
