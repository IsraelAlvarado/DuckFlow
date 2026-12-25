from __future__ import annotations

import hmac
import os
from typing import Callable
from urllib.parse import urlsplit

from fastapi import Header, HTTPException, Request

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
LOCAL_KEY = "local"


def is_local(request: Request) -> bool:
    if not request.client or request.client.host not in LOCAL_HOSTS:
        return False
    if "x-forwarded-for" in request.headers:
        return False
    urls = [f"//{request.headers.get('host', '')}", request.headers.get("origin")]
    return all(urlsplit(url).hostname in LOCAL_HOSTS for url in urls if url)


def key_checker(env_name: str, header: str, feature: str) -> Callable:
    def check(request: Request, provided: str = Header(default="", alias=header)) -> None:
        expected = os.getenv(env_name) or (LOCAL_KEY if is_local(request) else "")
        if not expected:
            raise HTTPException(503, f"Define {env_name} en el servidor para habilitar {feature}.")
        if not hmac.compare_digest(provided.encode(), expected.encode()):
            raise HTTPException(401, f"Clave de acceso incorrecta para {feature}.")

    return check
