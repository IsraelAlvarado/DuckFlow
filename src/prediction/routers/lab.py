"""
routers/lab.py — Laboratorio: muestras, resultados y trazabilidad.

  GET    /api/v1/lab/config
  GET    /api/v1/lab/summary
  POST   /api/v1/lab/evaluate
  GET    /api/v1/lab/samples
  POST   /api/v1/lab/samples
  GET    /api/v1/lab/samples/{id}
  PUT    /api/v1/lab/samples/{id}/result
  DELETE /api/v1/lab/samples/{id}
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core import lab
from core.module_dataset import publish
from core.deps import current_user

router = APIRouter(prefix="/lab")


class SampleBody(BaseModel):
    method: str
    source_area: str
    reception_id: Optional[str] = None
    lot: Optional[str] = None
    material: Optional[str] = None
    sampled_at: Optional[str] = None
    delivered_by: Optional[str] = None
    notes: Optional[str] = None


class EvaluateBody(BaseModel):
    method: str
    data: Dict[str, Any] = {}


class ResultBody(BaseModel):
    data: Dict[str, Any] = {}
    analyst: Optional[str] = None
    analyzed_at: Optional[str] = None


@router.get("/config")
def config() -> Dict[str, Any]:
    return lab.public_config()


@router.get("/summary")
def summary() -> Dict[str, Any]:
    return lab.summary()


@router.post("/evaluate")
def evaluate(body: EvaluateBody) -> Dict[str, Any]:
    result = lab.evaluate(body.method, body.data)
    return {key: result[key] for key in ("computed", "checks", "missing", "conclusion")}


@router.get("/samples")
def samples(method: str = "", status: str = "", date_from: str = "", date_to: str = "", q: str = "", limit: int = 0) -> Dict[str, Any]:
    return lab.listing(method, status, date_from, date_to, q, limit)


@router.post("/samples", status_code=201)
def create(body: SampleBody, user: Dict[str, Any] = Depends(current_user)) -> Dict[str, Any]:
    return lab.create_sample(user, body.model_dump())


@router.get("/samples/{sample_id}")
def detail(sample_id: str) -> Dict[str, Any]:
    return lab.get_sample(sample_id)


@router.put("/samples/{sample_id}/result")
def save_result(sample_id: str, body: ResultBody, user: Dict[str, Any] = Depends(current_user)) -> Dict[str, Any]:
    return lab.save_result(user, sample_id, body.model_dump())


@router.delete("/samples/{sample_id}")
def delete(sample_id: str, user: Dict[str, Any] = Depends(current_user)) -> Dict[str, bool]:
    if user["role"] not in lab.CONFIG["delete_roles"]:
        raise HTTPException(403, lab.MSG["forbidden"])
    lab.delete_sample(sample_id)
    return {"ok": True}


@router.post("/to-dataset")
def to_dataset(method: str) -> Dict[str, Any]:
    return publish(f"laboratorio_{method}", lab.dataset_rows(method))
