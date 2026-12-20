from __future__ import annotations
import logging, secrets
from datetime import timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo
from ..config import settings
from ..db import get_db, utcnow
from ..deps import ApiError, current_user, org_of, user_out
from ..models import PasswordResetToken, User
from ..schemas import LoginIn, ProfileIn, ResetConfirmIn, ResetRequestIn
from ..security import create_token, hash_password, sha256, verify_password
from ..services import audit
from ..services.alerts import send_email

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
log = logging.getLogger("uacmp.auth")
_DUMMY = hash_password("not-a-real-password")   # keeps timing equal for unknown emails


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    now = utcnow()
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    bad = ApiError(401, "invalid_credentials", "Email or password is incorrect.")
    if u is None or u.status != "active":
        verify_password(body.password, _DUMMY); raise bad
    if u.locked_until and u.locked_until > now:
        tz = ZoneInfo(org_of(db, u).timezone)
        raise ApiError(423, "account_locked", f"Too many failed logins. Try again after {u.locked_until.astimezone(tz):%H:%M}.")
    if not verify_password(body.password, u.password_hash):
        u.failed_attempts += 1
        if u.failed_attempts >= settings.login_max_failures:
            u.locked_until = now + timedelta(minutes=settings.login_lock_minutes); u.failed_attempts = 0
        db.commit(); raise bad
    u.failed_attempts = 0; u.locked_until = None; u.last_login_at = now
    db.commit()
    token, exp = create_token(u.id, u.role, u.org_id, body.remember)
    return {"access_token": token, "token_type": "bearer", "expires_at": exp, "user": user_out(u)}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    org = org_of(db, user)
    return {**user_out(user), "organization": {"id": org.id, "name": org.name, "currency": org.currency, "timezone": org.timezone}}


@router.patch("/me")
def update_me(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.name: user.name = body.name
    if body.new_password:
        if not body.current_password or not verify_password(body.current_password, user.password_hash):
            raise ApiError(422, "validation_error", "Current password is incorrect.")
        user.password_hash = hash_password(body.new_password)
    db.commit()
    return user_out(user)


@router.post("/password-reset/request", status_code=202)
def reset_request(body: ResetRequestIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.strip().lower(), User.status == "active"))
    if u:   # always answer 202 so the form cannot be used to find out which emails exist
        raw = secrets.token_urlsafe(32)
        db.add(PasswordResetToken(user_id=u.id, token_hash=sha256(raw), expires_at=utcnow() + timedelta(minutes=settings.reset_token_minutes)))
        db.commit()
        link = f"{settings.public_url}/reset-password?token={raw}"
        if send_email([u.email], "Reset your UACMP password", f"Use this link within {settings.reset_token_minutes} minutes:\n{link}") == "not_configured":
            log.warning("DEV reset link for %s: %s", u.email, link)
    return {"status": "accepted"}


@router.post("/password-reset/confirm")
def reset_confirm(body: ResetConfirmIn, db: Session = Depends(get_db)):
    t = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == sha256(body.token)))
    if t is None or t.used_at or t.expires_at < utcnow():
        raise ApiError(422, "validation_error", "This reset link is invalid or has expired. Request a new one.")
    u = db.get(User, t.user_id)
    u.password_hash = hash_password(body.new_password); u.failed_attempts = 0; u.locked_until = None
    t.used_at = utcnow(); db.commit()
    return {"status": "password_changed"}
