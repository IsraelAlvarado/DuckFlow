from __future__ import annotations

import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

import pandas as pd

from core.config import OPTIONS
from core.engine import ReadOptions, read_csv_detailed

CONFIG = OPTIONS["remote"]
FORMATS = [f["id"] for f in CONFIG["formats"]]
AUTO = "auto"


class RemoteError(ValueError):
    pass


def _check_host(host: str) -> None:
    if host in CONFIG["allow_hosts"] or not CONFIG["block_private"]:
        return
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except socket.gaierror as exc:
        raise RemoteError(f"No se pudo resolver el servidor '{host}'.") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%")[0])
        if not ip.is_global:
            raise RemoteError("No se permiten direcciones locales o privadas.")


def _check_url(url: str) -> None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in CONFIG["schemes"]:
        raise RemoteError(f"Esquema no admitido. Usa: {', '.join(CONFIG['schemes'])}.")
    if not parts.hostname:
        raise RemoteError("La URL no es válida.")
    _check_host(parts.hostname)


class _Guard(urllib.request.HTTPRedirectHandler):
    max_redirections = CONFIG["max_redirects"]

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(urllib.parse.urljoin(req.full_url, newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, method: str, headers: Dict[str, str], body: Optional[str]) -> Tuple[bytes, str]:
    _check_url(url)
    if method not in CONFIG["methods"]:
        raise RemoteError(f"Método no admitido. Usa: {', '.join(CONFIG['methods'])}.")
    if len(headers) > CONFIG["max_headers"]:
        raise RemoteError(f"El máximo de cabeceras es {CONFIG['max_headers']}.")
    request = urllib.request.Request(
        url,
        data=body.encode("utf-8") if body and method == "POST" else None,
        method=method,
        headers={"User-Agent": CONFIG["user_agent"], **headers},
    )
    opener = urllib.request.build_opener(_Guard)
    try:
        with opener.open(request, timeout=CONFIG["timeout"]) as response:
            raw = response.read(CONFIG["max_bytes"] + 1)
            kind = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        raise RemoteError(f"El servidor respondió con el error {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RemoteError(f"No se pudo conectar: {getattr(exc, 'reason', exc)}.") from exc
    if len(raw) > CONFIG["max_bytes"]:
        raise RemoteError(f"La respuesta supera el máximo de {CONFIG['max_bytes'] // 1_000_000} MB.")
    return raw, kind


def detect_format(raw: bytes, content_type: str) -> str:
    if "json" in content_type.lower():
        return "json"
    return "json" if raw.lstrip()[:1] in (b"{", b"[") else "csv"


def _records(payload: Any, path: str) -> Any:
    if path:
        for key in path.split("."):
            if isinstance(payload, list) and key.isdigit():
                payload = payload[int(key)]
            elif isinstance(payload, dict) and key in payload:
                payload = payload[key]
            else:
                raise RemoteError(f"La ruta JSON '{path}' no existe en la respuesta.")
        return payload
    if isinstance(payload, dict):
        lists = [v for v in payload.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        return lists[0] if lists else payload
    return payload


def read_json(raw: bytes, path: str) -> pd.DataFrame:
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RemoteError(f"La respuesta no es un JSON válido ({exc}).") from exc
    records = _records(payload, path)
    if isinstance(records, dict):
        records = [records]
    if not isinstance(records, list) or not records:
        raise RemoteError("El JSON no contiene registros. Indica la ruta de la lista.")
    return pd.json_normalize(records)


def load(url: str, method: str, headers: Dict[str, str], body: Optional[str], fmt: str,
         json_path: str, engine: str, options: ReadOptions) -> Tuple[pd.DataFrame, dict]:
    if fmt not in FORMATS:
        raise RemoteError("Formato no admitido.")
    raw, kind = fetch(url, method, headers, body)
    if not raw.strip():
        raise RemoteError("La respuesta está vacía.")
    resolved = detect_format(raw, kind) if fmt == AUTO else fmt
    if resolved == "json":
        return read_json(raw, json_path), {"format": "json", "json_path": json_path}
    df, details = read_csv_detailed(raw, engine, options)
    return df, {"format": "csv", **details}
