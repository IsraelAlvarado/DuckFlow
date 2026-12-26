"""
routers/auth.py — Inicio de sesión y administración de usuarios.

  GET    /api/v1/auth/status
  POST   /api/v1/auth/login
  GET    /api/v1/auth/me
  POST   /api/v1/auth/password
  GET    /api/v1/auth/users                 (admin)
  POST   /api/v1/auth/users                 (admin)
  POST   /api/v1/auth/users/{u}/password    (admin)
  POST   /api/v1/auth/users/{u}/active      (admin)
  DELETE /api/v1/auth/users/{u}             (admin)
"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from core import auth, mailer
from core.auth import CONFIG
from core.deps import current_user, require_role

router = APIRouter(prefix="/auth")
admin = Depends(require_role("admin"))


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=500)


class NewUser(Login):
    email: str
    role: str = CONFIG["default_role"]


class Email(BaseModel):
    email: str


class Notify(BaseModel):
    notify: bool


class Password(BaseModel):
    current: str = ""
    new: str = Field(min_length=1, max_length=500)


class Active(BaseModel):
    active: bool


@router.get("/status")
async def status():
    enabled = auth.enabled()
    try:
        configured = (not enabled) or auth.count_users() > 0
        error = auth.bootstrap_error
    except HTTPException as exc:
        configured, error = False, str(exc.detail)
    return {"enabled": enabled, "configured": configured, "error": error, "roles": CONFIG["roles"]}


@router.post("/login")
async def login(body: Login, request: Request):
    if not auth.enabled():
        raise HTTPException(400, CONFIG["messages"]["disabled"])
    if auth.count_users() == 0:
        raise HTTPException(503, auth.bootstrap_error or CONFIG["messages"]["not_configured"])
    return await run_in_threadpool(auth.login, body.username, body.password, auth.client_ip(request))


@router.get("/me")
async def me(user: Dict[str, Any] = Depends(current_user)):
    return {**user, "mail_enabled": mailer.enabled()}


@router.post("/email")
async def change_email(body: Email, user: Dict[str, Any] = Depends(current_user)):
    if not auth.enabled():
        raise HTTPException(400, CONFIG["messages"]["disabled"])
    return {"email": await run_in_threadpool(auth.set_email, user["username"], body.email)}


@router.post("/notifications")
async def change_notifications(body: Notify, user: Dict[str, Any] = Depends(current_user)):
    if not auth.enabled():
        raise HTTPException(400, CONFIG["messages"]["disabled"])
    auth.set_notify(user["username"], body.notify)
    return {"notify": body.notify}


@router.post("/mail/test")
async def mail_test(user: Dict[str, Any] = Depends(current_user)):
    await run_in_threadpool(mailer.send_test, user)
    return {"sent_to": user["email"]}


@router.post("/password")
async def change_password(body: Password, user: Dict[str, Any] = Depends(current_user)):
    if not auth.enabled():
        raise HTTPException(400, CONFIG["messages"]["disabled"])
    try:
        await run_in_threadpool(auth.login, user["username"], body.current, "password-change")
    except HTTPException as exc:
        if exc.status_code == 401:
            raise HTTPException(400, CONFIG["messages"]["wrong_current"])
        raise
    await run_in_threadpool(auth.set_password, user["username"], body.new)
    refreshed = auth._row(user["username"])
    return {"token": auth.issue_token(refreshed)}


@router.get("/users", dependencies=[admin])
async def users():
    return {"users": auth.list_users()}


@router.post("/users", dependencies=[admin])
async def add_user(body: NewUser):
    return await run_in_threadpool(auth.create_user, body.username, body.password, body.role, body.email)


def _target(username: str, actor: Dict[str, Any]) -> str:
    username = username.strip().lower()
    if not auth._row(username):
        raise HTTPException(404, CONFIG["messages"]["not_found"])
    return username


@router.post("/users/{username}/password", dependencies=[admin])
async def reset_password(username: str, body: Password, actor: Dict[str, Any] = Depends(current_user)):
    await run_in_threadpool(auth.set_password, _target(username, actor), body.new)
    return {"ok": True}


@router.post("/users/{username}/active", dependencies=[admin])
async def toggle(username: str, body: Active, actor: Dict[str, Any] = Depends(current_user)):
    target = _target(username, actor)
    if not body.active and (target == actor["username"] or (auth._row(target)["role"] == "admin" and auth.admin_count() <= 1)):
        raise HTTPException(400, CONFIG["messages"]["last_admin"])
    auth.set_active(target, body.active)
    return {"ok": True}


@router.delete("/users/{username}", dependencies=[admin])
async def remove(username: str, actor: Dict[str, Any] = Depends(current_user)):
    target = _target(username, actor)
    if target == actor["username"] or (auth._row(target)["role"] == "admin" and auth.admin_count() <= 1):
        raise HTTPException(400, CONFIG["messages"]["last_admin"])
    auth.delete_user(target)
    return {"deleted": target}
