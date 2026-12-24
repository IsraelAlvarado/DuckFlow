"""
routers/assistant.py — Asistente de IA para el dashboard.

  GET  /api/v1/assistant/status
  POST /api/v1/assistant/{id}/ask   body: {question}

El modelo solo recibe el esquema y una muestra; devuelve una especificación
(filtros y widgets) que se valida ejecutándola con el motor del dashboard.
"""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from core import ai
from core.config import OPTIONS
from core.store import require_dataset
from routers import dashboard

router = APIRouter()
CONFIG = OPTIONS["ai"]


def _context(dataset_id: str) -> str:
    df = dashboard._as_dates(require_dataset(dataset_id))
    groups = dashboard._columns(df)
    meta = {f["column"]: f for f in dashboard._filter_meta(df, groups)}
    lines: List[str] = [f"Filas: {len(df)}", "Columnas:"]
    for kind, columns in groups.items():
        for column in columns:
            info = meta.get(column, {})
            if kind == "category":
                options = ", ".join(map(str, info.get("options", [])[: CONFIG["max_filter_values"]]))
                detail = f"valores: {options}" if options else "muchos valores distintos"
            elif info:
                detail = f"rango: {info['min']} a {info['max']}"
            else:
                detail = ""
            lines.append(f"- {column} ({kind}) {detail}".rstrip())
    sample = df.head(CONFIG["sample_rows"]).astype(str).to_dict(orient="records")
    lines.append(f"Muestra: {sample}")
    return "\n".join(lines)


def _system() -> str:
    dash = OPTIONS["dashboard"]
    kinds = "; ".join(f"{k['id']}({', '.join(k['inputs'])})" for k in dash["kinds"])
    values = {
        "{kinds}": kinds,
        "{aggregations}": ", ".join(a["id"] for a in dash["aggregations"]),
        "{periods}": ", ".join(p["id"] for p in dash["periods"]),
    }
    prompt = CONFIG["system_prompt"]
    for token, value in values.items():
        prompt = prompt.replace(token, value)
    return prompt


def _sanitize(spec: Dict[str, Any]) -> Dict[str, Any]:
    filters = [f for f in (spec.get("filters") or []) if isinstance(f, dict) and f.get("column")]
    widgets = [w for w in (spec.get("widgets") or []) if isinstance(w, dict) and w.get("kind")]
    widgets = [{**w, "id": f"a{i}"} for i, w in enumerate(widgets[: CONFIG["max_widgets"]])]
    return {"filters": filters[: CONFIG["max_filters"]], "widgets": widgets}


@router.get("/assistant/status")
async def status():
    return ai.status()


@router.get("/assistant/models")
async def models():
    try:
        return {"models": await run_in_threadpool(ai.available_models), "default": ai.provider()["model"]}
    except ai.AIError as exc:
        raise HTTPException(502, str(exc))


@router.post("/assistant/{dataset_id}/ask")
async def ask(dataset_id: str, body: Dict[str, Any]):
    question = str(body.get("question", "")).strip()
    if not question:
        raise HTTPException(400, "Escribe una pregunta.")
    if len(question) > CONFIG["max_question_chars"]:
        raise HTTPException(400, f"La pregunta supera los {CONFIG['max_question_chars']} caracteres.")
    context = _context(dataset_id)
    try:
        raw = await run_in_threadpool(ai.ask_json, _system(), f"{context}\n\nPregunta: {question}", body.get("model"))
    except ai.AIError as exc:
        raise HTTPException(exc.code if exc.code == 400 else 502, str(exc))
    spec = _sanitize(raw)
    try:
        checked = await dashboard.query(dataset_id, spec)
    except HTTPException as exc:
        raise HTTPException(422, f"La IA propuso una configuración no válida: {exc.detail}")
    return {"answer": str(raw.get("answer", ""))[:1000], **spec, "rows": checked["rows"], "total": checked["total"]}
