"""Authentication endpoints for email/password JWT auth."""
from __future__ import annotations

import os

from flask import Blueprint, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from billing.auth import (
    CurrentUser,
    create_access_token,
    decode_access_token,
    ensure_auth_user,
    resolve_current_user,
)
from db.connection import get_connection


auth_bp = Blueprint("auth", __name__, url_prefix="/auth")
ALLOW_DEV_TOKEN = os.getenv("ALLOW_DEV_TOKEN_LOGIN", "true").lower() in ("1", "true", "yes")


def _normalize_email(value: str | None) -> str:
    return (value or "").strip().lower()


def _user_payload(user: CurrentUser) -> dict:
    return {"id": user.id, "email": user.email, "auth_provider": user.auth_provider}


@auth_bp.route("/register", methods=["POST"])
def register():
    body = request.get_json(silent=True) or {}
    email = _normalize_email(body.get("email"))
    password = str(body.get("password") or "")
    display_name = str(body.get("name") or "").strip() or None

    if not email or "@" not in email:
        return jsonify({"error": "valid email is required"}), 400
    if len(password) < 8:
        return jsonify({"error": "password must be at least 8 characters"}), 400

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM app_users WHERE email = %s AND password_hash IS NOT NULL", (email,))
        existing = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    if existing:
        return jsonify({"error": "account already exists"}), 409

    password_hash = generate_password_hash(password)
    user = ensure_auth_user(
        email=email,
        auth_provider="password",
        auth_provider_user_id=f"password:{email}",
        display_name=display_name,
        password_hash=password_hash,
    )
    token = create_access_token(user)
    return jsonify({"token": token, "user": _user_payload(user)})


@auth_bp.route("/login", methods=["POST"])
def login():
    body = request.get_json(silent=True) or {}
    email = _normalize_email(body.get("email"))
    password = str(body.get("password") or "")

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT id, email, auth_provider, password_hash
            FROM app_users
            WHERE email = %s
            """,
            (email,),
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if not row or not row[3] or not check_password_hash(row[3], password):
        return jsonify({"error": "invalid email or password"}), 401

    user = CurrentUser(id=int(row[0]), email=row[1], auth_provider=row[2])
    token = create_access_token(user)
    return jsonify({"token": token, "user": _user_payload(user)})


@auth_bp.route("/me")
def me():
    try:
        user = resolve_current_user(request)
    except Exception:
        return jsonify({"error": "auth_required"}), 401
    return jsonify({"user": _user_payload(user)})


@auth_bp.route("/dev-token", methods=["POST"])
def dev_token():
    """Create a local developer token without a registration flow.

    Disable in production by setting ALLOW_DEV_TOKEN_LOGIN=false.
    """
    if not ALLOW_DEV_TOKEN:
        return jsonify({"error": "dev token login disabled"}), 404

    body = request.get_json(silent=True) or {}
    email = _normalize_email(body.get("email")) or "developer@safeguard.local"
    user = ensure_auth_user(
        email=email,
        auth_provider="dev",
        auth_provider_user_id=f"dev:{email}",
        display_name="Developer",
    )
    token = create_access_token(user)
    return jsonify({"token": token, "user": _user_payload(user)})


@auth_bp.route("/verify-token", methods=["POST"])
def verify_token():
    body = request.get_json(silent=True) or {}
    token = str(body.get("token") or "").strip()
    if not token:
        return jsonify({"error": "token is required"}), 400
    try:
        claims = decode_access_token(token)
    except Exception as exc:
        return jsonify({"error": "invalid token", "message": str(exc)}), 401
    return jsonify({"claims": claims})
