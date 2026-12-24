from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections import deque
from typing import Any, Dict

from core.config import OPTIONS

CONFIG = OPTIONS["ai"]
_CALLS: deque = deque()
_MODELS: Dict[str, Any] = {"at": 0.0, "items": []}


class AIError(RuntimeError):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


def provider() -> Dict[str, Any]:
    name = CONFIG["provider"]
    spec = CONFIG["providers"].get(name)
    if not spec:
        raise AIError(f"Proveedor de IA no configurado: {name}.")
    model = os.getenv(spec.get("model_env", "")) or spec["model"]
    return {"name": name, **spec, "model": model}


def status() -> Dict[str, Any]:
    spec = provider()
    return {"enabled": bool(os.getenv(spec["key_env"])), "provider": spec["name"], "model": spec["model"], "key_env": spec["key_env"]}


def _throttle() -> None:
    now = time.monotonic()
    while _CALLS and now - _CALLS[0] > 60:
        _CALLS.popleft()
    if len(_CALLS) >= CONFIG["max_calls_per_minute"]:
        raise AIError("Se alcanzó el límite de consultas por minuto. Intenta de nuevo en unos segundos.")
    _CALLS.append(now)


def _http_message(exc: urllib.error.HTTPError, spec: Dict[str, Any]) -> str:
    try:
        detail = json.load(exc)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        detail = ""
    message = f"El proveedor de IA respondió con el error {exc.code} (modelo: {spec['model']})."
    return f"{message} {detail[:300]}".strip()


def list_models() -> list:
    spec = provider()
    key = os.getenv(spec["key_env"])
    if not key:
        raise AIError(f"Falta la variable de entorno {spec['key_env']}.")
    request = urllib.request.Request(f"{spec['models_endpoint']}?pageSize=200", headers={spec["key_header"]: key})
    try:
        with urllib.request.urlopen(request, timeout=CONFIG["timeout"]) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        raise AIError(_http_message(exc, spec)) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AIError(f"No se pudo conectar con el proveedor de IA: {getattr(exc, 'reason', exc)}.") from exc
    excluded = CONFIG["model_exclude"]
    return sorted(
        name for name in (
            m["name"].removeprefix("models/") for m in data.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
        ) if not any(token in name for token in excluded)
    )


def available_models() -> list:
    if time.monotonic() - _MODELS["at"] > CONFIG["models_cache_seconds"] or not _MODELS["items"]:
        _MODELS.update(at=time.monotonic(), items=list_models())
    return _MODELS["items"]


def resolve_model(requested: str | None) -> str | None:
    if not requested:
        return None
    if requested not in available_models():
        raise AIError("El modelo seleccionado no está disponible.", 400)
    return requested


def _gemini(spec: Dict[str, Any], key: str, system: str, user: str) -> str:
    url = spec["endpoint"].format(model=spec["model"])
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {
            "temperature": CONFIG["temperature"],
            "maxOutputTokens": CONFIG["max_tokens"],
            "responseMimeType": "application/json",
        },
    }
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", spec["key_header"]: key},
    )
    try:
        with urllib.request.urlopen(request, timeout=CONFIG["timeout"]) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        raise AIError(_http_message(exc, spec), exc.code) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AIError(f"No se pudo conectar con el proveedor de IA: {getattr(exc, 'reason', exc)}.") from exc
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIError("El proveedor de IA devolvió una respuesta vacía o bloqueada.") from exc


ADAPTERS = {"gemini": _gemini}


def _generate(adapter, spec: Dict[str, Any], key: str, system: str, user: str) -> str:
    first: AIError | None = None
    for model in [spec["model"], *spec.get("fallback_models", [])]:
        for attempt in range(CONFIG["retries"] + 1):
            try:
                return adapter({**spec, "model": model}, key, system, user)
            except AIError as exc:
                first = first or exc
                if exc.code not in CONFIG["retry_codes"]:
                    if model == spec["model"]:
                        raise
                    break
                if attempt < CONFIG["retries"]:
                    time.sleep(CONFIG["retry_delay"] * (attempt + 1))
    raise first


def ask_json(system: str, user: str, model: str | None = None) -> Dict[str, Any]:
    spec = provider()
    if model:
        spec = {**spec, "model": resolve_model(model), "fallback_models": []}
    key = os.getenv(spec["key_env"])
    if not key:
        raise AIError(f"Falta la variable de entorno {spec['key_env']}.")
    adapter = ADAPTERS.get(spec["name"])
    if not adapter:
        raise AIError(f"Sin adaptador para el proveedor {spec['name']}.")
    _throttle()
    text = _generate(adapter, spec, key, system, user).strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        result = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AIError("La respuesta de la IA no tiene un formato válido.") from exc
    if not isinstance(result, dict):
        raise AIError("La respuesta de la IA no tiene un formato válido.")
    return result
