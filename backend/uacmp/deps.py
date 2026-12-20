from __future__ import annotations
import jwt
from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from .db import get_db
from .models import Organization, User
from .security import decode_token

bearer = HTTPBearer(auto_error=False)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message); self.status = status; self.code = code; self.message = message


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if creds is None: raise ApiError(401, "token_expired", "Sign in to continue.")
    try:
        claims = decode_token(creds.credentials)
    except jwt.ExpiredSignatureError:
        raise ApiError(401, "token_expired", "Your session has expired. Please sign in again.")
    except jwt.PyJWTError:
        raise ApiError(401, "token_expired", "Sign in to continue.")
    user = db.get(User, int(claims["sub"]))
    if user is None or user.status != "active":
        raise ApiError(401, "token_expired", "Sign in to continue.")
    return user   # role is re-read from the database on every request (NFR-SEC-04)


def require(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles: raise ApiError(403, "forbidden", "Your role cannot perform this action.")
        return user
    return dep


admin = require("administrator")
staff = require("administrator", "viewer")     # read-only organization-wide views


def org_of(db: Session, user: User) -> Organization:
    return db.get(Organization, user.org_id)


class Page:
    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
        self.page = page; self.size = page_size; self.offset = (page - 1) * page_size


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "status": u.status, "team_id": u.team_id,
            "team_name": u.team.name if u.team else None, "last_login_at": u.last_login_at, "created_at": u.created_at,
            "locked": bool(u.locked_until and u.locked_until > __import__("datetime").datetime.now(__import__("datetime").timezone.utc))}
