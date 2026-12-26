"""
core/auth.py — Usuarios, contraseñas con hash y tokens firmados.

Los usuarios viven en un SQLite propio (AUTH_DB_PATH). El token es stateless
(HMAC-SHA256) pero se valida contra la tabla en cada petición, de modo que borrar
un usuario o cambiar su contraseña invalida sus sesiones.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

from fastapi import HTTPException, Request

from core.config import OPTIONS
from core.database import Database

CONFIG = OPTIONS["auth"]
_USERNAME = re.compile(CONFIG["username_pattern"])
_EMAIL = re.compile(CONFIG["email_pattern"])
_lock = threading.Lock()
_database: Optional[Database] = None
_user_cache: Dict[str, Tuple[float, Optional[Dict[str, Any]]]] = {}
_secret_cache: Optional[bytes] = None
bootstrap_error = ""
_attempts: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)


def enabled() -> bool:
    flag = os.getenv("AUTH_ENABLED")
    return CONFIG["enabled"] if flag is None else flag.lower() in ("1", "true", "yes")


def _sqlite_path() -> Path:
    default = Path(os.getenv("DB_PATH", "data/catalog.sqlite")).with_name("users.sqlite")
    return Path(os.getenv("AUTH_DB_PATH", str(default)))


def _sqlite_setup(con: sqlite3.Connection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            pv INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    columns = [c[1] for c in con.execute("PRAGMA table_info(users)")]
    if "email" not in columns:
        con.execute("ALTER TABLE users ADD COLUMN email TEXT")
    if "notify" not in columns:
        con.execute("ALTER TABLE users ADD COLUMN notify INTEGER NOT NULL DEFAULT 1")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users (email) WHERE email IS NOT NULL")


def _db() -> Database:
    global _database
    if _database is None:
        _database = Database(_sqlite_path, _sqlite_setup)
    return _database


def _secret() -> bytes:
    global _secret_cache
    env = os.getenv("AUTH_SECRET")
    if env:
        return env.encode()
    if _secret_cache is None:
        _secret_cache = _stored_secret().encode()
    return _secret_cache


def _stored_secret() -> str:
    db = _db()
    if db.mysql:
        query = "SELECT setting_value AS value FROM app_settings WHERE setting_key = 'auth_secret'"
        row = db.one(query)
        if not row:
            db.execute("INSERT OR IGNORE INTO app_settings (setting_key, setting_value) VALUES ('auth_secret', ?)", [secrets.token_hex(32)])
            row = db.one(query)
        return row["value"]
    file = _sqlite_path().parent / "auth_secret"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(secrets.token_hex(32))
        file.chmod(0o600)
    return file.read_text().strip()


def hash_password(password: str) -> str:
    p = CONFIG["scrypt"]
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=p["n"], r=p["r"], p=p["p"], dklen=32)
    return "$".join(["scrypt", str(p["n"]), str(p["r"]), str(p["p"]), base64.b64encode(salt).decode(), base64.b64encode(digest).decode()])


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, digest = stored.split("$")
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


_DUMMY = None


def _normalize(username: str) -> str:
    return username.strip().lower()


def _validate(username: str, password: Optional[str] = None, role: Optional[str] = None) -> None:
    if not _USERNAME.fullmatch(username):
        raise HTTPException(400, CONFIG["messages"]["bad_username"])
    if password is not None and len(password) < CONFIG["min_password_length"]:
        raise HTTPException(400, CONFIG["messages"]["short_password"].format(min=CONFIG["min_password_length"]))
    if role is not None and role not in CONFIG["roles"]:
        raise HTTPException(400, CONFIG["messages"]["bad_role"])


def _row(username: str) -> Optional[Dict[str, Any]]:
    return _db().one("SELECT username, password_hash, role, active, pv, email, notify FROM users WHERE username = ?", [username])


def _forget(username: str) -> None:
    _user_cache.pop(username, None)


def _cached_row(username: str) -> Optional[Dict[str, Any]]:
    ttl = CONFIG["user_cache_seconds"] if _db().mysql else 0
    hit = _user_cache.get(username)
    if ttl and hit and hit[0] > time.monotonic():
        return hit[1]
    row = _row(username)
    if ttl:
        _user_cache[username] = (time.monotonic() + ttl, row)
    return row


def count_users() -> int:
    return _db().one("SELECT COUNT(*) AS n FROM users")["n"]


def list_users() -> List[Dict[str, Any]]:
    rows = _db().all("SELECT username, role, active, created_at, email, notify FROM users ORDER BY created_at, username")
    return [{"username": r["username"], "role": r["role"], "active": bool(r["active"]), "created_at": str(r["created_at"]), "email": r["email"] or "", "notify": bool(r["notify"])} for r in rows]


def normalize_email(email: Optional[str], required: bool = True) -> Optional[str]:
    value = (email or "").strip().lower()
    if not value:
        if required:
            raise HTTPException(400, CONFIG["messages"]["email_required"])
        return None
    if len(value) > CONFIG["email_max_length"] or not _EMAIL.fullmatch(value):
        raise HTTPException(400, CONFIG["messages"]["bad_email"])
    return value


def _email_taken(email: str, username: str) -> bool:
    row = _db().one("SELECT username FROM users WHERE email = ? AND username <> ?", [email, username])
    return row is not None


def create_user(username: str, password: str, role: str, email: Optional[str] = None, email_required: bool = True) -> Dict[str, Any]:
    username = _normalize(username)
    _validate(username, password, role)
    email = normalize_email(email, email_required)
    with _lock:
        if _row(username):
            raise HTTPException(409, CONFIG["messages"]["exists"])
        if email and _email_taken(email, username):
            raise HTTPException(409, CONFIG["messages"]["email_exists"])
        _db().execute("INSERT INTO users (username, password_hash, role, email) VALUES (?, ?, ?, ?)", [username, hash_password(password), role, email])
    _forget(username)
    return {"username": username, "role": role}


def set_email(username: str, email: str) -> str:
    email = normalize_email(email)
    with _lock:
        if _email_taken(email, username):
            raise HTTPException(409, CONFIG["messages"]["email_exists"])
        _db().execute("UPDATE users SET email = ? WHERE username = ?", [email, username])
    _forget(username)
    return email


def set_notify(username: str, notify: bool) -> None:
    _db().execute("UPDATE users SET notify = ? WHERE username = ?", [int(notify), username])
    _forget(username)


def set_password(username: str, password: str) -> None:
    _validate(username, password)
    _db().execute("UPDATE users SET password_hash = ?, pv = pv + 1 WHERE username = ?", [hash_password(password), username])
    _forget(username)


def set_active(username: str, active: bool) -> None:
    _db().execute("UPDATE users SET active = ?, pv = pv + 1 WHERE username = ?", [int(active), username])
    _forget(username)


def delete_user(username: str) -> None:
    _db().execute("DELETE FROM users WHERE username = ?", [username])
    _forget(username)


def admin_count() -> int:
    return _db().one("SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND active = 1")["n"]


def bootstrap() -> Optional[str]:
    """Crea el administrador inicial desde variables de entorno si no hay usuarios."""
    global bootstrap_error
    if not enabled():
        return None
    try:
        if count_users():
            return None
    except HTTPException as exc:
        bootstrap_error = str(exc.detail)
        return None
    username, password = os.getenv("ADMIN_USERNAME", ""), os.getenv("ADMIN_PASSWORD", "")
    if not (username and password):
        return None
    try:
        create_user(username, password, "admin", os.getenv("ADMIN_EMAIL"), email_required=False)
    except HTTPException as exc:
        bootstrap_error = f"ADMIN_USERNAME/ADMIN_PASSWORD: {exc.detail}"
        print(f"[auth] No se creó el administrador inicial. {bootstrap_error}")
        return None
    bootstrap_error = ""
    return _normalize(username)


def _sign(payload: bytes) -> str:
    return hmac.new(_secret(), payload, hashlib.sha256).hexdigest()


def issue_token(user: Dict[str, Any]) -> str:
    body = base64.urlsafe_b64encode(json.dumps({
        "sub": user["username"], "pv": user["pv"], "exp": int(time.time() + CONFIG["token_ttl_hours"] * 3600),
    }).encode())
    return f"{body.decode()}.{_sign(body)}"


def _throttle(key: Tuple[str, str]) -> None:
    window, limit = CONFIG["login_window_seconds"], CONFIG["login_max_attempts"]
    now = time.monotonic()
    attempts = _attempts[key]
    while attempts and now - attempts[0] > window:
        attempts.popleft()
    if len(attempts) >= limit:
        raise HTTPException(429, CONFIG["messages"]["throttled"])


def login(username: str, password: str, client: str) -> Dict[str, Any]:
    global _DUMMY
    username = _normalize(username)
    key = (client, username)
    _throttle(key)
    user = _row(username)
    if _DUMMY is None:
        _DUMMY = hash_password(secrets.token_hex(8))
    valid = verify_password(password, user["password_hash"] if user else _DUMMY)
    if not (user and valid and user["active"]):
        _attempts[key].append(time.monotonic())
        raise HTTPException(401, CONFIG["messages"]["invalid"])
    _attempts.pop(key, None)
    return {"token": issue_token(user), "user": {"username": user["username"], "role": user["role"]}}


def user_from_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        body, signature = token.rsplit(".", 1)
        if not hmac.compare_digest(signature, _sign(body.encode())):
            return None
        data = json.loads(base64.urlsafe_b64decode(body))
    except (ValueError, TypeError):
        return None
    if data.get("exp", 0) < time.time():
        return None
    user = _cached_row(data.get("sub", ""))
    if not user or not user["active"] or user["pv"] != data.get("pv"):
        return None
    return {"username": user["username"], "role": user["role"], "email": user["email"] or "", "notify": bool(user["notify"])}


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "")
