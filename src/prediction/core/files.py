"""
core/files.py — Respaldo de los archivos de datos (parquet, historiales, modelos) en Google Drive.

El disco local sigue siendo la copia de trabajo. Con FILE_STORAGE=drive cada archivo
escrito se sube a Drive, los borrados se replican y los archivos que faltan en el disco
(por ejemplo tras un nuevo despliegue) se descargan al arrancar o al usarlos.
"""
from __future__ import annotations

import base64
import json
import os
import queue
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from core.config import OPTIONS

CONFIG = OPTIONS["files"]
DRIVE = CONFIG["drive"]
MSG = CONFIG["messages"]
API = DRIVE["api_url"]
UPLOAD = DRIVE["upload_url"]
FOLDER_MIME = "application/vnd.google-apps.folder"
SEPARATOR = "__"

DATA_DIR = Path(os.getenv("DATA_DIR", "data/datasets"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

_lock = threading.RLock()
_jobs: "queue.Queue[Tuple[str, Path]]" = queue.Queue()
_worker: Optional[threading.Thread] = None
_session: Any = None
_root: Optional[str] = None
_index: Optional[Dict[str, Dict[str, Any]]] = None
_state: Dict[str, str] = {"error": "", "synced_at": ""}


def enabled() -> bool:
    return os.getenv(CONFIG["backend_env"], CONFIG["backend"]).strip().lower() == "drive"


def _name(path: Path) -> str:
    return path.resolve().relative_to(DATA_DIR.resolve()).as_posix().replace("/", SEPARATOR)


def _path(name: str) -> Path:
    return DATA_DIR.joinpath(*name.split(SEPARATOR))


def _credentials() -> Any:
    from google.oauth2 import service_account
    from google.oauth2.credentials import Credentials

    account = os.getenv(DRIVE["service_account_env"], "").strip()
    if account:
        try:
            info = json.loads(account if account.startswith("{") else base64.b64decode(account))
        except ValueError as exc:
            raise RuntimeError(MSG["bad_credentials"]) from exc
        return service_account.Credentials.from_service_account_info(info, scopes=[DRIVE["scopes"]["service_account"]])
    refresh = os.getenv(DRIVE["refresh_token_env"], "")
    client, secret = os.getenv(DRIVE["client_id_env"], ""), os.getenv(DRIVE["client_secret_env"], "")
    if not (refresh and client and secret):
        raise RuntimeError(MSG["not_configured"])
    return Credentials(None, refresh_token=refresh, client_id=client, client_secret=secret,
                       token_uri=DRIVE["token_uri"], scopes=[DRIVE["scopes"]["oauth"]])


def _new_session() -> Any:
    from google.auth.transport.requests import AuthorizedSession

    return AuthorizedSession(_credentials())


def _http(method: str, url: str, **kwargs: Any) -> Any:
    global _session
    if _session is None:
        _session = _new_session()
    response = _session.request(method, url, timeout=DRIVE["timeout"], **kwargs)
    if not response.ok:
        raise RuntimeError(_describe(response))
    return response


def _describe(response: Any) -> str:
    """Resume el error de Drive con su causa y una sugerencia, sin exponer la URL de la sesión."""
    try:
        error = response.json()["error"]
        reasons = [item.get("reason", "") for item in error.get("errors", [])] + [error.get("status", "")]
        detail = error.get("message", "")
    except (ValueError, KeyError, TypeError, AttributeError):
        reasons, detail = [], response.text[:200]
    hint = next((MSG["hints"][r] for r in reasons if r in MSG["hints"]), MSG["hints"].get(str(response.status_code), ""))
    reason = next((r for r in reasons if r), "")
    return " ".join(part for part in (f"Drive {response.status_code}" + (f" ({reason})" if reason else "") + ":", detail, hint) if part)


def _root_id() -> str:
    global _root
    if _root:
        return _root
    configured = os.getenv(DRIVE["folder_env"], "").strip()
    if configured:
        _root = configured
        return _root
    name = DRIVE["folder_name"]
    found = _http("GET", f"{API}/files", params={
        "q": f"name = '{name}' and mimeType = '{FOLDER_MIME}' and trashed = false",
        "fields": "files(id)", "pageSize": 1, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
    }).json()["files"]
    _root = found[0]["id"] if found else _http("POST", f"{API}/files", params={"supportsAllDrives": "true"},
                                                json={"name": name, "mimeType": FOLDER_MIME}).json()["id"]
    return _root


def _files() -> Dict[str, Dict[str, Any]]:
    global _index
    if _index is None:
        index: Dict[str, Dict[str, Any]] = {}
        token = None
        while True:
            params = {
                "q": f"'{_root_id()}' in parents and trashed = false", "fields": "nextPageToken, files(id, name, size)",
                "pageSize": DRIVE["page_size"], "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
            }
            if token:
                params["pageToken"] = token
            page = _http("GET", f"{API}/files", params=params).json()
            index.update({f["name"]: {"id": f["id"], "size": int(f.get("size") or 0)} for f in page["files"]})
            token = page.get("nextPageToken")
            if not token:
                break
        _index = index
    return _index


def _upload(path: Path) -> None:
    if not path.exists():
        return
    name, size = _name(path), path.stat().st_size
    with _lock:
        known = _files().get(name)
        common = {"uploadType": "resumable", "supportsAllDrives": "true"}
        if known:
            start = _http("PATCH", f"{UPLOAD}/files/{known['id']}", params=common, json={})
        else:
            start = _http("POST", f"{UPLOAD}/files", params=common, json={"name": name, "parents": [_root_id()]})
        with path.open("rb") as handle:
            done = _http("PUT", start.headers["Location"], data=handle, headers={"Content-Length": str(size)}).json()
        _files()[name] = {"id": done["id"], "size": size}
    _state.update(error="", synced_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def _delete(path: Path) -> None:
    with _lock:
        known = _files().pop(_name(path), None)
        if known:
            _http("DELETE", f"{API}/files/{known['id']}", params={"supportsAllDrives": "true"})


def _download(name: str) -> None:
    target = _path(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".part")
    response = _http("GET", f"{API}/files/{_files()[name]['id']}", params={"alt": "media", "supportsAllDrives": "true"}, stream=True)
    with temp.open("wb") as handle:
        for chunk in response.iter_content(1024 * 1024):
            handle.write(chunk)
    temp.replace(target)


def _work() -> None:
    while True:
        action, path = _jobs.get()
        for attempt in range(1, CONFIG["retries"] + 1):
            try:
                _upload(path) if action == "save" else _delete(path)
                break
            except Exception as exc:
                print(f"[files] {action} {path.name} intento {attempt}: {exc}")
                _state["error"] = str(exc)
                time.sleep(CONFIG["retry_seconds"] * attempt)
        _jobs.task_done()


def _enqueue(action: str, path: Path) -> None:
    global _worker
    if not CONFIG["async_upload"]:
        _upload(path) if action == "save" else _delete(path)
        return
    with _lock:
        if _worker is None:
            _worker = threading.Thread(target=_work, name="drive-sync", daemon=True)
            _worker.start()
    _jobs.put((action, path))


def save(path: Path) -> None:
    if enabled():
        _enqueue("save", path)


def remove(path: Path) -> None:
    if enabled():
        _enqueue("remove", path)


def ensure(path: Path) -> bool:
    """Descarga el archivo desde Drive si falta en el disco. Devuelve True si queda disponible."""
    if path.exists():
        return True
    if not enabled():
        return False
    try:
        with _lock:
            if _name(path) not in _files():
                return False
            _download(_name(path))
        return True
    except Exception as exc:
        print(f"[files] No se pudo restaurar {path.name}: {exc}")
        return False


def restore() -> int:
    """Al arrancar: baja los archivos pequeños que faltan; los grandes se bajan al usarlos."""
    if not enabled():
        return 0
    limit = CONFIG["eager_max_mb"] * 1024 * 1024
    restored = 0
    try:
        with _lock:
            for name, info in list(_files().items()):
                if info["size"] <= limit and not _path(name).exists():
                    _download(name)
                    restored += 1
        print(f"[files] Google Drive activo: {len(_files())} archivo(s), {restored} restaurado(s).")
    except Exception as exc:
        print(f"[files] No se pudo sincronizar con Google Drive: {exc}")
    return restored


def flush() -> None:
    if not enabled():
        return
    deadline = time.monotonic() + CONFIG["flush_seconds"]
    while _jobs.unfinished_tasks and time.monotonic() < deadline:
        time.sleep(0.2)


def status() -> Dict[str, Any]:
    """Estado de la sincronización; con Drive activo consulta la carpeta en vivo."""
    global _index
    info: Dict[str, Any] = {
        "enabled": enabled(), "connected": False, "folder_url": "", "file_count": 0,
        "pending": _jobs.unfinished_tasks, "error": _state["error"], "synced_at": _state["synced_at"],
    }
    if not info["enabled"]:
        return info
    try:
        with _lock:
            _index = None
            info["file_count"] = len(_files())
            info["folder_url"] = DRIVE["folder_url"].format(id=_root_id())
        info["connected"] = True
    except Exception as exc:
        info["error"] = str(exc)
    return info
