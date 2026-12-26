from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from fastapi import HTTPException, Request

from core import auth
from core.context import current_owner

ANONYMOUS = {"username": "", "role": "admin"}


async def current_user(request: Request) -> Dict[str, Any]:
    if not auth.enabled():
        current_owner.set("")
        return ANONYMOUS
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else ""
    user = auth.user_from_token(token) if token else None
    if user is None:
        raise HTTPException(401, auth.CONFIG["messages"]["unauthenticated"])
    current_owner.set(user["username"])
    return user


def require_role(role: str) -> Callable:
    async def check(request: Request) -> Dict[str, Any]:
        user = await current_user(request)
        if user["role"] != role:
            raise HTTPException(403, auth.CONFIG["messages"]["forbidden"])
        return user

    return check
