"""
core/mailer.py — Envío de correos por SMTP, configurado con variables de entorno.

  MAIL_PROVIDER: smtp (por defecto si hay SMTP_HOST) | brevo | resend
  SMTP: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, SMTP_SECURITY (starttls|ssl|none)
  API HTTPS: MAIL_API_KEY y MAIL_FROM (remitente verificado en el proveedor)
  APP_URL (opcional): enlace que se incluye en los mensajes.

Hosts como Railway (planes Free, Trial y Hobby) bloquean el SMTP saliente: usa un proveedor por API HTTPS.
"""
from __future__ import annotations

import json
import smtplib
import ssl
import urllib.error
import urllib.request
import threading
import time
from email.message import EmailMessage
from email.utils import formataddr
import os
from typing import Dict, Optional, Tuple

from fastapi import HTTPException

from core import auth
from core.config import OPTIONS

CONFIG = OPTIONS["mail"]
_recent: Dict[Tuple[str, str], float] = {}
_lock = threading.Lock()


def provider() -> str:
    return (os.getenv("MAIL_PROVIDER") or ("smtp" if os.getenv("SMTP_HOST") else "")).lower()


def enabled() -> bool:
    name = provider()
    if name == "smtp":
        return bool(os.getenv("SMTP_HOST"))
    return name in CONFIG["providers"] and bool(os.getenv("MAIL_API_KEY") and os.getenv("MAIL_FROM"))


def _clean(text: str) -> str:
    return " ".join(str(text).split())


def _payload(kind: str, sender: str, to: str, subject: str, body: str) -> dict:
    if kind == "brevo":
        return {"sender": {"name": CONFIG["sender_name"], "email": sender}, "to": [{"email": to}], "subject": subject, "textContent": body}
    return {"from": f"{CONFIG['sender_name']} <{sender}>", "to": [to], "subject": subject, "text": body}


def send_api(name: str, to: str, subject: str, body: str) -> None:
    spec = CONFIG["providers"][name]
    data = json.dumps(_payload(spec["payload"], os.environ["MAIL_FROM"], to, _clean(subject)[: CONFIG["subject_max_length"]], body)).encode()
    request = urllib.request.Request(spec["url"], data=data, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json",
        spec["auth_header"]: spec["auth_prefix"] + os.environ["MAIL_API_KEY"],
        "User-Agent": "DuckFlow/1.0",
    })
    try:
        with urllib.request.urlopen(request, timeout=CONFIG["timeout_seconds"]):
            pass
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{name} respondió {exc.code}: {exc.read(300).decode('utf-8', 'replace')}")


def send(to: str, subject: str, body: str) -> None:
    name = provider()
    if name in CONFIG["providers"]:
        return send_api(name, to, subject, body)
    host = os.getenv("SMTP_HOST")
    if not host:
        raise RuntimeError("Define MAIL_PROVIDER (brevo o resend) o SMTP_HOST.")
    user, password = os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASSWORD", "")
    sender = os.getenv("SMTP_FROM") or user
    if not sender:
        raise RuntimeError("Define SMTP_FROM o SMTP_USER.")
    security = os.getenv("SMTP_SECURITY", CONFIG["default_security"]).lower()
    port = int(os.getenv("SMTP_PORT", CONFIG["default_port"] if security != "ssl" else 465))
    message = EmailMessage()
    message["From"] = formataddr(("DuckFlow", sender)) if "<" not in sender else sender
    message["To"] = to
    message["Subject"] = _clean(subject)[: CONFIG["subject_max_length"]]
    message.set_content(body)
    timeout = CONFIG["timeout_seconds"]
    context = ssl.create_default_context()
    client = smtplib.SMTP_SSL(host, port, timeout=timeout, context=context) if security == "ssl" else smtplib.SMTP(host, port, timeout=timeout)
    with client:
        if security == "starttls":
            client.starttls(context=context)
        if user:
            client.login(user, password)
        client.send_message(message)


def render(template: str, **values: str) -> Tuple[str, str]:
    spec = CONFIG["templates"][template]
    safe = {k: _clean(v) for k, v in values.items()}
    return spec["subject"].format(**safe), spec["body"].format(**safe)


def _deliver(to: str, subject: str, body: str) -> None:
    try:
        send(to, subject, body)
    except Exception as exc:
        print(f"[mail] No se pudo enviar a {to}: {type(exc).__name__}: {exc}")


def queue(to: str, subject: str, body: str) -> None:
    threading.Thread(target=_deliver, args=(to, subject, body), daemon=True).start()


def send_test(user: Dict) -> None:
    if not enabled():
        raise HTTPException(503, OPTIONS["auth"]["messages"]["mail_disabled"])
    if not user.get("email"):
        raise HTTPException(400, OPTIONS["auth"]["messages"]["email_required"])
    subject, body = render("test", user=user["username"])
    try:
        send(user["email"], subject, body)
    except OSError as exc:
        hint = f" {OPTIONS['auth']['messages']['mail_blocked']}" if provider() == "smtp" else ""
        raise HTTPException(502, f"{OPTIONS['auth']['messages']['mail_failed']} {type(exc).__name__}: {exc}.{hint}")
    except Exception as exc:
        raise HTTPException(502, f"{OPTIONS['auth']['messages']['mail_failed']} {type(exc).__name__}: {exc}")


def notify_card_assigned(username: str, actor: str, card: str, board: str, team: str, due_date: str) -> None:
    if not enabled() or username == actor:
        return
    recipient = auth._row(username)
    if not recipient or not recipient["email"] or not recipient["notify"] or not recipient["active"]:
        return
    key = (username, card)
    with _lock:
        now = time.monotonic()
        if now - _recent.get(key, 0) < CONFIG["min_interval_seconds"]:
            return
        _recent[key] = now
    url = os.getenv("APP_URL", "")
    subject, body = render(
        "card_assigned", user=username, actor=actor, card=card, board=board, team=team,
        due=CONFIG["templates"]["due_line"].format(date=due_date) if due_date else "",
        link=CONFIG["templates"]["link_line"].format(url=url) if url else "",
    )
    queue(recipient["email"], subject, body)
