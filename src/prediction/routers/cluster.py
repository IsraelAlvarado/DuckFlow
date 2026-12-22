"""
routers/cluster.py — Clustering y PCA.

Endpoints:
  POST /api/v1/cluster/{id}/evaluate   ← K-Means para un rango de grupos
  POST /api/v1/cluster/{id}/run        ← ejecuta un algoritmo de clustering
  POST /api/v1/cluster/{id}/pca        ← análisis de componentes principales

body keys (comunes):
  columns   : list[str]  columnas numéricas
  scaler    : standard | minmax | robust | none
  save_as   : str        nombre del dataset resultante (opcional)

body keys (run):    algorithm, params
body keys (evaluate): k_min, k_max
body keys (pca):    n_components, color_by
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException

from core.clustering import (
    ALGORITHMS,
    CONFIG,
    PCA_CONFIG,
    default_params,
    load_class,
    metrics,
    new_pca,
    plot_indices,
    prepare,
    profile,
    projection,
    unique_name,
    validate_params,
)
from core.store import add_step, load_history, register, require_dataset, save_history

router = APIRouter()


@contextmanager
def bad_request():
    try:
        yield
    except ValueError as exc:
        raise HTTPException(400, str(exc))


def _record(dataset_id: str, entry: dict) -> None:
    history = load_history(dataset_id)
    key = (entry["kind"], entry.get("algorithm"))
    history["clusterings"] = [
        e for e in history["clusterings"] if (e["kind"], e.get("algorithm")) != key
    ] + [entry]
    save_history(dataset_id, history)


def _save(dataset_id: str, frame: pd.DataFrame, name: str, params: dict, log: str) -> dict:
    info = register(frame, name)
    step = {"type": "transform", "params": params, "log": [log]}
    save_history(info["id"], add_step(load_history(dataset_id), step))
    return info


def _round(values) -> list:
    return [round(float(v), 4) for v in values]


@router.post("/cluster/{dataset_id}/evaluate")
async def evaluate(dataset_id: str, body: Dict[str, Any]):
    df = require_dataset(dataset_id).reset_index(drop=True)
    limits = CONFIG["k_range"]
    with bad_request():
        _, _, data, matrix = prepare(df, body)
        low = int(body.get("k_min", limits["min"]))
        high = int(body.get("k_max", limits["max"]))
        if not limits["min"] <= low <= high <= limits["max"]:
            raise ValueError(f"El rango de grupos debe estar entre {limits['min']} y {limits['max']}.")
        algorithm, param = CONFIG["evaluate_algorithm"], CONFIG["evaluate_param"]
        base, model_class = default_params(algorithm), load_class(ALGORITHMS[algorithm]["class"])
        rows = []
        for k in range(low, min(high, len(data) - 1) + 1):
            model = model_class(**{**base, param: k})
            result = metrics(matrix, model.fit_predict(matrix))
            inertia = getattr(model, "inertia_", None)
            rows.append({
                "k": k,
                "inertia": None if inertia is None else round(float(inertia), 4),
                "silhouette": result["silhouette"],
            })
    scored = [r for r in rows if r["silhouette"] is not None]
    best = max(scored, key=lambda r: r["silhouette"])["k"] if scored else None
    return {"algorithm": algorithm, "rows": rows, "suggested_k": best, "rows_used": len(data)}


@router.post("/cluster/{dataset_id}/run")
async def run_clustering(dataset_id: str, body: Dict[str, Any]):
    df = require_dataset(dataset_id).reset_index(drop=True)
    algorithm = body.get("algorithm", next(iter(ALGORITHMS)))
    with bad_request():
        params = validate_params(algorithm, body.get("params"))
        columns, scaler, data, matrix = prepare(df, body)
        spec = ALGORITHMS[algorithm]
        if spec.get("max_rows") and len(data) > spec["max_rows"]:
            raise ValueError(
                f"{spec['label']} admite hasta {spec['max_rows']:,} filas; el dataset tiene {len(data):,}."
            )
        labels = np.asarray(load_class(spec["class"])(**params).fit_predict(matrix))

    plane, explained = projection(matrix)
    picked = plot_indices(len(data))
    result = metrics(matrix, labels)
    groups = profile(data, labels)
    column = unique_name(CONFIG["label_column"], df.columns)

    entry = {
        "kind": "cluster", "algorithm": algorithm, "columns": columns, "scaler": scaler,
        "params": params, "column": column,
        "results": {**result, "sizes": {str(r["cluster"]): r["size"] for r in groups["rows"]}},
    }
    _record(dataset_id, entry)

    saved = None
    if name := (body.get("save_as") or "").strip():
        frame = df.copy()
        frame[column] = pd.Series(labels, index=data.index).astype("Int64")
        saved = _save(
            dataset_id, frame, name,
            {"operation": "cluster", "algorithm": algorithm, "columns": columns,
             "scaler": scaler, "params": params, "column": column},
            f"{spec['label']}: {result['clusters']} grupos en la columna {column}",
        )

    return {
        "algorithm": algorithm,
        "columns": columns,
        "scaler": scaler,
        "params": params,
        "rows_used": len(data),
        "rows_excluded": len(df) - len(data),
        "column": column,
        "metrics": result,
        "profile": groups,
        "projection": {
            "x": _round(plane[picked, 0]),
            "y": _round(plane[picked, 1]),
            "cluster": labels[picked].tolist(),
            "explained": explained,
            "shown": len(picked),
        },
        "saved": saved,
    }


@router.post("/cluster/{dataset_id}/pca")
async def run_pca(dataset_id: str, body: Dict[str, Any]):
    df = require_dataset(dataset_id).reset_index(drop=True)
    with bad_request():
        columns, scaler, data, matrix = prepare(df, body)
        fitted = min(len(columns), PCA_CONFIG["max_components"], len(data))
        wanted = int(body.get("n_components", PCA_CONFIG["default_components"]))
        if not 2 <= wanted <= fitted:
            raise ValueError(f"Los componentes deben estar entre 2 y {fitted}.")
        color_by = body.get("color_by") or None
        if color_by and color_by not in df.columns:
            raise ValueError("La columna para colorear no existe.")
        if color_by and df[color_by].nunique() > PCA_CONFIG["max_groups"]:
            raise ValueError(
                f"'{color_by}' tiene más de {PCA_CONFIG['max_groups']} valores distintos para colorear."
            )

    model = new_pca(fitted).fit(matrix)
    scores = model.transform(matrix)
    ratio = model.explained_variance_ratio_
    cumulative = np.cumsum(ratio)
    target = next((i + 1 for i, v in enumerate(cumulative) if v >= PCA_CONFIG["variance_target"]), None)
    picked = plot_indices(len(data))
    names = [unique_name(f"{PCA_CONFIG['prefix']}{i}", df.columns) for i in range(1, wanted + 1)]

    entry = {
        "kind": "pca", "columns": columns, "scaler": scaler, "n_components": wanted,
        "fitted": fitted, "names": names,
        "results": {"explained": _round(ratio), "cumulative": _round(cumulative),
                    "components_for_target": target},
    }
    _record(dataset_id, entry)

    saved = None
    if name := (body.get("save_as") or "").strip():
        frame = df.copy()
        for i, column in enumerate(names):
            frame[column] = pd.Series(scores[:, i], index=data.index)
        saved = _save(
            dataset_id, frame, name,
            {"operation": "pca", "columns": columns, "scaler": scaler,
             "n_components": wanted, "names": names},
            f"PCA: {wanted} componentes ({', '.join(names)})",
        )

    return {
        "columns": columns,
        "scaler": scaler,
        "rows_used": len(data),
        "rows_excluded": len(df) - len(data),
        "explained": _round(ratio),
        "cumulative": _round(cumulative),
        "variance_target": PCA_CONFIG["variance_target"],
        "components_for_target": target,
        "names": names,
        "loadings": [
            {"name": names[i], "variance": round(float(ratio[i]) * 100, 2),
             "values": _round(model.components_[i])}
            for i in range(wanted)
        ],
        "projection": {
            "x": _round(scores[picked, 0]),
            "y": _round(scores[picked, 1]),
            "group": (df.loc[data.index, color_by].astype(str).to_numpy()[picked].tolist()
                      if color_by else None),
            "color_by": color_by,
            "shown": len(picked),
        },
        "saved": saved,
    }
