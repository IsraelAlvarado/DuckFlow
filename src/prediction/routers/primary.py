"""
routers/primary.py — Procesos primarios: registros de control por sala y módulo.

  GET    /api/v1/primary/config
  POST   /api/v1/primary/evaluate
  GET    /api/v1/primary
  POST   /api/v1/primary
  GET    /api/v1/primary/{id}
  PATCH  /api/v1/primary/{id}
  DELETE /api/v1/primary/{id}
  POST   /api/v1/primary/to-dataset
"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from core import primary
from core.deps import current_user
from core.module_dataset import publish

router = APIRouter(prefix="/primary")


@router.get("/config")
def config() -> Dict[str, Any]:
    return primary.public_config()


@router.post("/evaluate")
def evaluate(body: Dict[str, Any]) -> Dict[str, Any]:
    result = primary.evaluate(body)
    return {key: result[key] for key in ("computed", "checks", "defects", "missing", "conclusion")}


@router.get("")
def listing(date_from: str = "", date_to: str = "", q: str = "", room: str = "", conclusion: str = "", limit: int = 0) -> Dict[str, Any]:
    return primary.listing(date_from, date_to, q, room, conclusion, limit)


@router.post("", status_code=201)
def create(body: Dict[str, Any], user: Dict[str, Any] = Depends(current_user)) -> Dict[str, Any]:
    return primary.create(user, body)


@router.post("/to-dataset")
def to_dataset() -> Dict[str, Any]:
    return publish("procesos_primarios", primary.dataset_rows())


@router.get("/{record_id}")
def detail(record_id: str) -> Dict[str, Any]:
    return primary.get(record_id)


@router.patch("/{record_id}")
def update(record_id: str, body: Dict[str, Any], user: Dict[str, Any] = Depends(current_user)) -> Dict[str, Any]:
    return primary.update(user, record_id, body)


@router.delete("/{record_id}")
def delete(record_id: str, user: Dict[str, Any] = Depends(current_user)) -> Dict[str, bool]:
    if user["role"] not in primary.CONFIG["delete_roles"]:
        raise HTTPException(403, primary.MSG["forbidden"])
    primary.delete(record_id)
    return {"ok": True}
