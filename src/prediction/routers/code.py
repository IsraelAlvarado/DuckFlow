"""
routers/code.py — Ejecución de código Python sobre un dataset en un subproceso aislado.

  GET  /api/v1/code/config
  POST /api/v1/code/{id}/run   body: {code, save_as?}
"""
from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core.access import key_checker
from core.config import OPTIONS
from core.store import register, require_dataset

CONFIG = OPTIONS["code"]
RUNNER = Path(__file__).resolve().parent.parent / "core" / "code_runner.py"
_SLOTS = threading.BoundedSemaphore(CONFIG["max_concurrent"])

router = APIRouter(prefix="/code", dependencies=[Depends(key_checker("CODE_ACCESS_KEY", "X-Code-Key", "la ejecución de código"))])


class Run(BaseModel):
    code: str
    save_as: Optional[str] = None


def _limits() -> None:
    memory = CONFIG["memory_mb"] * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_DATA, (memory, memory))
    resource.setrlimit(resource.RLIMIT_CPU, (CONFIG["timeout"], CONFIG["timeout"]))
    size = CONFIG["max_file_mb"] * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
    os.setsid()


def _execute(df: pd.DataFrame, code: str) -> Dict[str, Any]:
    if not _SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Hay demasiadas ejecuciones en curso. Intenta de nuevo en unos segundos.")
    try:
        with tempfile.TemporaryDirectory(prefix="duckflow-code-") as work:
            Path(work, "code.py").write_text(code, encoding="utf-8")
            df.to_parquet(Path(work, "input.parquet"), index=False)
            Path(work, "config.json").write_text(json.dumps({
                key: CONFIG[key] for key in ("allowed_imports", "blocked_events", "read_paths", "dataset_var", "result_var", "max_output_chars")
            }), encoding="utf-8")
            started = time.monotonic()
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", str(RUNNER), work],
                    cwd=work, env={"PATH": os.defpath, "HOME": work, "TMPDIR": work, "MPLCONFIGDIR": work, **{k: str(v) for k, v in CONFIG["env"].items()}},
                    stdin=subprocess.DEVNULL, capture_output=True, timeout=CONFIG["timeout"] + 5,
                    preexec_fn=_limits,
                )
            except subprocess.TimeoutExpired:
                return {"error": f"La ejecución superó el límite de {CONFIG['timeout']} segundos.", "stdout": "", "frame": None}
            elapsed = round(time.monotonic() - started, 2)
            output_file = Path(work, "output.json")
            if not output_file.exists():
                detail = proc.stderr.decode("utf-8", "replace")[-CONFIG["max_output_chars"]:]
                return {"error": detail or "La ejecución terminó sin resultado (límite de memoria o de CPU).", "stdout": "", "frame": None, "elapsed": elapsed}
            out = json.loads(output_file.read_text(encoding="utf-8"))
            frame = pd.read_parquet(Path(work, "result.parquet")) if out["has_result"] else None
            return {"error": out["error"], "stdout": out["stdout"], "frame": frame, "elapsed": elapsed}
    finally:
        _SLOTS.release()


@router.get("/config")
async def config():
    return {key: CONFIG[key] for key in ("dataset_var", "result_var", "template", "timeout", "allowed_imports", "max_preview_rows")}


@router.post("/{dataset_id}/run")
async def run(dataset_id: str, body: Run):
    code = body.code.strip()
    if not code:
        raise HTTPException(400, "Escribe el código a ejecutar.")
    if len(code) > CONFIG["max_code_chars"]:
        raise HTTPException(400, f"El código supera los {CONFIG['max_code_chars']} caracteres.")
    df = require_dataset(dataset_id)
    result = await run_in_threadpool(_execute, df, code)
    frame: Optional[pd.DataFrame] = result.pop("frame")
    response: Dict[str, Any] = {**result, "result": None, "dataset": None}
    if frame is not None:
        preview = frame.head(CONFIG["max_preview_rows"])
        response["result"] = {
            "columns": list(map(str, preview.columns)),
            "rows": json.loads(preview.to_json(orient="values", date_format="iso")),
            "total": len(frame),
        }
        name = (body.save_as or "").strip()
        if name and not result["error"]:
            response["dataset"] = register(frame, name if name.lower().endswith(".csv") else f"{name}.csv")
    return response
