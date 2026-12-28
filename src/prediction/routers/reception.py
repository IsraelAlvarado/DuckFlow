"""
routers/reception.py — Recepción de materia prima.

  GET    /api/v1/reception/config
  GET    /api/v1/reception/next-lot
  GET    /api/v1/reception
  POST   /api/v1/reception
  GET    /api/v1/reception/{id}
  PATCH  /api/v1/reception/{id}
  DELETE /api/v1/reception/{id}
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core import reception
from core.module_dataset import publish
from core.deps import current_user

router = APIRouter(prefix="/reception")


class ReceptionBody(BaseModel):
    lot: Optional[str] = None
    material: Optional[str] = None
    origin_type: Optional[str] = None
    origin_name: Optional[str] = None
    station: Optional[str] = None
    pond: Optional[str] = None
    weight: Optional[float] = None
    unit: Optional[str] = None
    containers: Optional[int] = None
    container_type: Optional[str] = None
    received_at: Optional[str] = None
    cert_asc: Optional[str] = None
    cert_bap: Optional[str] = None
    sulfite: Optional[str] = None
    contamination_free: Optional[str] = None
    notes: Optional[str] = None


@router.get("/config")
def config() -> Dict[str, Any]:
    return reception.public_config()


@router.get("/next-lot")
def next_lot(received_at: str = "") -> Dict[str, str]:
    return {"lot": reception.suggest_lot(received_at)}


@router.get("")
def listing(date_from: str = "", date_to: str = "", q: str = "", origin_type: str = "", limit: int = 0) -> Dict[str, Any]:
    return reception.listing(date_from, date_to, q, origin_type, limit)


@router.post("", status_code=201)
def create(body: ReceptionBody, user: Dict[str, Any] = Depends(current_user)) -> Dict[str, Any]:
    return reception.create(user, body.model_dump())


@router.post("/to-dataset")
def to_dataset() -> Dict[str, Any]:
    return publish("recepcion", reception.listing("", "", "", "", reception.CONFIG["max_limit"])["items"])


@router.get("/{reception_id}")
def detail(reception_id: str) -> Dict[str, Any]:
    return reception.get(reception_id)


@router.patch("/{reception_id}")
def update(reception_id: str, body: ReceptionBody) -> Dict[str, Any]:
    return reception.update(reception_id, body.model_dump(exclude_unset=True))


@router.delete("/{reception_id}")
def delete(reception_id: str, user: Dict[str, Any] = Depends(current_user)) -> Dict[str, bool]:
    if user["role"] not in reception.CONFIG["delete_roles"]:
        raise HTTPException(403, reception.MSG["forbidden"])
    reception.delete(reception_id)
    return {"ok": True}
