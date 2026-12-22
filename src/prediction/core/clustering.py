"""
core/clustering.py — Lógica compartida de clustering y PCA.
Los algoritmos, escaladores y límites se definen en options.yaml (sección cluster).
"""
from __future__ import annotations

from importlib import import_module
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.metrics import calinski_harabasz_score, davies_bouldin_score, silhouette_score

from core.config import OPTIONS

CONFIG = OPTIONS["cluster"]
ALGORITHMS: Dict[str, dict] = CONFIG["algorithms"]
SCALERS: Dict[str, dict] = {s["id"]: s for s in CONFIG["scalers"]}
PCA_CONFIG = CONFIG["pca"]
SEED = CONFIG["seed"]
NOISE = -1


def load_class(path: str):
    module, name = path.rsplit(".", 1)
    return getattr(import_module(module), name)


def default_params(algorithm: str) -> Dict[str, Any]:
    return {name: field["default"] for name, field in ALGORITHMS[algorithm]["params"].items()}


def _bounds(field: dict) -> str:
    low, high = field.get("min"), field.get("max")
    if low is not None and high is not None:
        return f"estar entre {low} y {high}"
    return f"ser como mínimo {low}" if low is not None else f"ser como máximo {high}"


def validate_params(algorithm: str, raw: Optional[dict]) -> Dict[str, Any]:
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Algoritmo no soportado. Usa: {', '.join(ALGORITHMS)}.")
    raw = raw or {}
    params: Dict[str, Any] = {}
    for name, field in ALGORITHMS[algorithm]["params"].items():
        value = raw.get(name, field["default"])
        kind = field["type"]
        try:
            if kind == "int":
                value = int(value)
            elif kind == "float":
                value = float(value)
            elif value not in field["options"]:
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError(f"Valor inválido en '{field['label']}'.")
        if kind in ("int", "float"):
            low, high = field.get("min"), field.get("max")
            if (low is not None and value < low) or (high is not None and value > high):
                raise ValueError(f"'{field['label']}' debe {_bounds(field)}.")
        params[name] = value
    return params


def prepare(df: pd.DataFrame, body: dict) -> Tuple[List[str], str, pd.DataFrame, np.ndarray]:
    columns = [
        c for c in dict.fromkeys(body.get("columns", []))
        if c in df.columns and pd.api.types.is_numeric_dtype(df[c])
    ]
    if len(columns) < CONFIG["min_columns"]:
        raise ValueError(f"Selecciona al menos {CONFIG['min_columns']} columnas numéricas.")
    scaler = body.get("scaler", CONFIG["default_scaler"])
    if scaler not in SCALERS:
        raise ValueError(f"Escalado no soportado. Usa: {', '.join(SCALERS)}.")
    data = df[columns].replace([np.inf, -np.inf], np.nan).dropna()
    if len(data) < CONFIG["min_rows"]:
        raise ValueError(
            f"Se necesitan al menos {CONFIG['min_rows']} filas completas; hay {len(data)}."
        )
    path = SCALERS[scaler].get("class")
    matrix = load_class(path)().fit_transform(data) if path else data.to_numpy(dtype=float)
    return columns, scaler, data, matrix


def unique_name(name: str, taken) -> str:
    candidate, index = name, 2
    while candidate in taken:
        candidate, index = f"{name}_{index}", index + 1
    return candidate


def metrics(matrix: np.ndarray, labels: np.ndarray) -> Dict[str, Any]:
    kept = labels != NOISE
    found = np.unique(labels[kept])
    out: Dict[str, Any] = {
        "clusters": int(len(found)),
        "noise": int((~kept).sum()),
        "silhouette": None,
        "davies_bouldin": None,
        "calinski_harabasz": None,
    }
    if len(found) < 2 or kept.sum() <= len(found):
        return out
    x, y = matrix[kept], labels[kept]
    sample = CONFIG["silhouette_sample"]
    out["silhouette"] = round(float(silhouette_score(
        x, y, sample_size=sample if sample < len(x) else None, random_state=SEED)), 4)
    out["davies_bouldin"] = round(float(davies_bouldin_score(x, y)), 4)
    out["calinski_harabasz"] = round(float(calinski_harabasz_score(x, y)), 2)
    return out


def plot_indices(total: int) -> np.ndarray:
    limit = CONFIG["max_plot_points"]
    if total <= limit:
        return np.arange(total)
    return np.sort(np.random.default_rng(SEED).choice(total, limit, replace=False))


def new_pca(components: int) -> PCA:
    return PCA(n_components=components, svd_solver=PCA_CONFIG["solver"], random_state=PCA_CONFIG["seed"])


def projection(matrix: np.ndarray) -> Tuple[np.ndarray, List[float]]:
    model = new_pca(min(2, matrix.shape[1])).fit(matrix)
    return model.transform(matrix), [round(float(v), 4) for v in model.explained_variance_ratio_]


def profile(data: pd.DataFrame, labels: np.ndarray) -> Dict[str, Any]:
    frame = data.assign(_label=labels)
    rows = [
        {
            "cluster": int(label),
            "size": int(len(group)),
            "pct": round(len(group) / len(frame) * 100, 2),
            "means": {c: round(float(group[c].mean()), 4) for c in data.columns},
        }
        for label, group in frame.groupby("_label")
    ]
    return {
        "rows": rows,
        "overall": {c: round(float(data[c].mean()), 4) for c in data.columns},
    }
