"""
routers/models.py — Modelos guardados y predicción con datos nuevos.

Endpoints:
  GET    /api/v1/models
  POST   /api/v1/models                       ← guarda un modelo del último entrenamiento
  DELETE /api/v1/models/{id}
  GET    /api/v1/models/{id}/download
  POST   /api/v1/models/{id}/predict          ← dataset cargado o filas manuales
  POST   /api/v1/models/{id}/predict-file     ← archivo CSV nuevo

body keys (save):    dataset_id, model, name
body keys (predict): dataset_id | rows, save_as
"""
from __future__ import annotations

import io
import json
from typing import Any, Dict, Optional

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from core.engine import DEFAULT_ENGINE, ReadOptions, read_csv_detailed
from core.model_store import (
    PREDICT,
    bundle_file,
    delete_model,
    get_meta,
    list_models,
    predict_frame,
    save_model,
)
from core.store import register, require_dataset
from routers.datasets import read_options
from routers.train import CLASSIFICATION_MODELS, REGRESSION_MODELS, _training_cache

router = APIRouter()


def _require_meta(model_id: str) -> dict:
    meta = get_meta(model_id)
    if meta is None:
        raise HTTPException(404, "Modelo no encontrado.")
    return meta


def _respond(model_id: str, df: pd.DataFrame, save_as: str, limit: Optional[int] = None) -> Dict[str, Any]:
    try:
        result = predict_frame(model_id, df)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    predictions = result["predictions"]
    shown = [*predictions.columns, *result["inputs"]]
    if result["target"] in df.columns:
        shown.append(result["target"])
    view = pd.concat([predictions, df.drop(columns=predictions.columns, errors="ignore")], axis=1)
    view = view[list(dict.fromkeys(shown))].head(limit or PREDICT["preview_rows"])

    saved = None
    if name := save_as.strip():
        saved = register(pd.concat([df, predictions], axis=1), name)

    return {
        "rows": json.loads(view.to_json(orient="records")),
        "columns": view.columns.tolist(),
        "total": len(df),
        "prediction_column": result["column"],
        "summary": result["summary"],
        "imputed": result["imputed"],
        "evaluation": result["evaluation"],
        "saved": saved,
    }


@router.get("/models")
async def models_list():
    return {"models": list_models()}


@router.post("/models")
async def models_save(body: Dict[str, Any]):
    dataset_id, algorithm = body.get("dataset_id"), body.get("model")
    require_dataset(str(dataset_id))
    cached = _training_cache.get(dataset_id)
    if not cached or algorithm not in cached["models"]:
        raise HTTPException(
            409, "No hay un entrenamiento reciente de ese modelo. Vuelve a entrenar y guárdalo."
        )
    registry = CLASSIFICATION_MODELS if cached["task"] == "classification" else REGRESSION_MODELS
    label = registry[algorithm]["label"]
    name = (body.get("name") or "").strip() or f"{label} - {cached['target']}"
    return save_model(name, dataset_id, algorithm, label, cached)


@router.delete("/models/{model_id}")
async def models_delete(model_id: str):
    if not delete_model(model_id):
        raise HTTPException(404, "Modelo no encontrado.")
    return {"deleted": model_id}


@router.get("/models/{model_id}/download")
async def models_download(model_id: str):
    meta = _require_meta(model_id)
    path = bundle_file(model_id)
    if path is None:
        raise HTTPException(404, "Archivo del modelo no encontrado.")
    return FileResponse(path, media_type="application/octet-stream", filename=f"{meta['name']}.joblib")


@router.post("/models/{model_id}/predict")
async def models_predict(model_id: str, body: Dict[str, Any]):
    _require_meta(model_id)
    save_as = body.get("save_as") or ""
    if body.get("rows"):
        return _respond(model_id, pd.DataFrame(body["rows"]), "", limit=len(body["rows"]))
    if not body.get("dataset_id"):
        raise HTTPException(400, "Indica 'dataset_id' o 'rows'.")
    return _respond(model_id, require_dataset(body["dataset_id"]).reset_index(drop=True), save_as)


@router.post("/models/{model_id}/predict-file")
async def models_predict_file(
    model_id: str,
    file: UploadFile = File(...),
    save_as: str = Form(""),
    engine: str = Form(DEFAULT_ENGINE),
    options: ReadOptions = Depends(read_options),
):
    _require_meta(model_id)
    try:
        df, _ = read_csv_detailed(io.BytesIO(await file.read()), engine, options)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return _respond(model_id, df, save_as)
