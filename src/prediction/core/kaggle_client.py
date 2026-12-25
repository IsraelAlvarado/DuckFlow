"""
core/kaggle_client.py — Kaggle CLI wrapper used by the kaggle router.
"""
from __future__ import annotations

import os
import subprocess


def kaggle_env() -> dict:
    env = os.environ.copy()
    key = os.getenv("api_token_kaggle", "")
    user = os.getenv("KAGGLE_USERNAME", "")
    if user:
        env["KAGGLE_USERNAME"] = user
    if key and key != "your_kaggle_api_token_here":
        env["KAGGLE_API_TOKEN" if key.startswith("KGAT_") else "KAGGLE_KEY"] = key
    return env


AUTH_HINTS = (
    "authentication required", "malformed api access token", "401", "403", "unauthorized", "forbidden",
)


def describe_error(result: subprocess.CompletedProcess, default: str) -> str:
    raw = "\n".join(p.strip() for p in (result.stderr, result.stdout) if p and p.strip())
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    detail = " ".join(lines[:3])[:400]
    lowered = raw.lower()
    if any(h in lowered for h in AUTH_HINTS):
        return (
            "Kaggle rechazó las credenciales o faltan. Define KAGGLE_USERNAME y api_token_kaggle "
            "(clave clásica o token que empieza con KGAT_) en el servidor."
            + (f" Detalle: {detail}" if detail else "")
        )
    if "connection" in lowered or "max retries" in lowered or "timed out" in lowered:
        return f"No se pudo conectar con Kaggle desde el servidor. Detalle: {detail}"
    return f"{default} (código {result.returncode})" + (f" Detalle: {detail}" if detail else "")


def run_cmd(cmd: list[str], timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=kaggle_env(),
        timeout=timeout,
    )