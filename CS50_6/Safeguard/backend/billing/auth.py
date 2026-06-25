"""Current-user resolution for production JWT auth and local demo fallback."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from flask import Request
import jwt

from db.connection import get_connection


DEFAULT_DEMO_EMAIL = os.getenv("DEMO_USER_EMAIL", "demo@safeguard.local")
AUTH_JWT_SECRET = os.getenv("AUTH_JWT_SECRET", "dev-only-change-me")
AUTH_JWT_ISSUER = os.getenv("AUTH_JWT_ISSUER", "safeguard-ai")
AUTH_JWT_AUDIENCE = os.getenv("AUTH_JWT_AUDIENCE", "safeguard-web")
AUTH_TOKEN_TTL_HOURS = int(os.getenv("AUTH_TOKEN_TTL_HOURS", "168"))
ALLOW_DEMO_AUTH = os.getenv("ALLOW_DEMO_AUTH", "true").lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class CurrentUser:
    id: int
    email: str
    auth_provider: str


def _normalize_email(value: str | None) -> str:
    email = (value or DEFAULT_DEMO_EMAIL).strip().lower()
    return email or DEFAULT_DEMO_EMAIL


def ensure_demo_user(email: str | None = None) -> CurrentUser:
    normalized = _normalize_email(email)
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO app_users (email, auth_provider, auth_provider_user_id)
            VALUES (%s, 'demo', %s)
            ON CONFLICT (email) DO UPDATE
            SET updated_at = NOW()
            RETURNING id, email, auth_provider
            """,
            (normalized, f"demo:{normalized}"),
        )
        user_id, user_email, provider = cur.fetchone()

        cur.execute(
            """
            INSERT INTO subscriptions (user_id, plan, status, provider)
            VALUES (%s, 'free', 'inactive', 'demo')
            ON CONFLICT (user_id, provider) DO NOTHING
            """,
            (user_id,),
        )
        cur.execute(
            """
            INSERT INTO credit_wallets (user_id, balance)
            VALUES (%s, 0)
            ON CONFLICT (user_id) DO NOTHING
            """,
            (user_id,),
        )
        conn.commit()
        return CurrentUser(id=int(user_id), email=user_email, auth_provider=provider)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def ensure_auth_user(
    *,
    email: str,
    auth_provider: str = "password",
    auth_provider_user_id: str | None = None,
    display_name: str | None = None,
    password_hash: str | None = None,
) -> CurrentUser:
    normalized = _normalize_email(email)
    provider_user_id = auth_provider_user_id or f"{auth_provider}:{normalized}"
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO app_users (
                email, auth_provider, auth_provider_user_id, display_name, password_hash
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (email) DO UPDATE
            SET auth_provider = EXCLUDED.auth_provider,
                auth_provider_user_id = COALESCE(app_users.auth_provider_user_id, EXCLUDED.auth_provider_user_id),
                display_name = COALESCE(EXCLUDED.display_name, app_users.display_name),
                password_hash = COALESCE(EXCLUDED.password_hash, app_users.password_hash),
                updated_at = NOW()
            RETURNING id, email, auth_provider
            """,
            (normalized, auth_provider, provider_user_id, display_name, password_hash),
        )
        user_id, user_email, provider = cur.fetchone()

        cur.execute(
            """
            INSERT INTO subscriptions (user_id, plan, status, provider)
            VALUES (%s, 'free', 'inactive', 'auth')
            ON CONFLICT (user_id, provider) DO NOTHING
            """,
            (user_id,),
        )
        cur.execute(
            """
            INSERT INTO credit_wallets (user_id, balance)
            VALUES (%s, 0)
            ON CONFLICT (user_id) DO NOTHING
            """,
            (user_id,),
        )
        conn.commit()
        return CurrentUser(id=int(user_id), email=user_email, auth_provider=provider)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def create_access_token(user: CurrentUser) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "provider": user.auth_provider,
        "iss": AUTH_JWT_ISSUER,
        "aud": AUTH_JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=AUTH_TOKEN_TTL_HOURS)).timestamp()),
    }
    return jwt.encode(payload, AUTH_JWT_SECRET, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    return jwt.decode(
        token,
        AUTH_JWT_SECRET,
        algorithms=["HS256"],
        audience=AUTH_JWT_AUDIENCE,
        issuer=AUTH_JWT_ISSUER,
    )


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("Authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    token = header.split(" ", 1)[1].strip()
    return token or None


def _user_from_token(token: str) -> CurrentUser:
    claims = decode_access_token(token)
    email = str(claims.get("email") or "").strip().lower()
    provider = str(claims.get("provider") or "password")
    subject = str(claims.get("sub") or "")
    if not email:
        raise ValueError("Token is missing email")
    return ensure_auth_user(
        email=email,
        auth_provider=provider,
        auth_provider_user_id=f"{provider}:{subject or email}",
    )


def resolve_current_user(request: Request) -> CurrentUser:
    token = _bearer_token(request)
    if token:
        try:
            return _user_from_token(token)
        except Exception as exc:
            raise PermissionError("Invalid or expired authentication token") from exc

    if ALLOW_DEMO_AUTH:
        return ensure_demo_user(request.headers.get("X-Demo-User-Email"))

    raise PermissionError("Authentication required")
