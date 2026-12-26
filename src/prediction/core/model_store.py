"""
core/model_store.py — Persistencia de modelos entrenados y predicción con datos nuevos.
Cada modelo se guarda como {id}.joblib (modelo, escalado y esquema) y {id}.json (resumen).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

from core.clustering import unique_name
from core.config import OPTIONS
from core.context import current_owner
from core import files
from core.store import DATA_DIR, dataset_meta, make_id

PREDICT = OPTIONS["predict"]
MODELS_DIR = DATA_DIR / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)


def _bundle_path(model_id: str):
    return MODELS_DIR / f"{model_id}.joblib"


def _meta_path(model_id: str):
    return MODELS_DIR / f"{model_id}.json"


def build_schema(X_raw: pd.DataFrame, features: List[str], medians: pd.Series) -> Dict[str, Any]:
    numeric = [c for c in X_raw.columns if pd.api.types.is_numeric_dtype(X_raw[c]) and c in features]
    categorical: Dict[str, List[str]] = {}
    for column in X_raw.columns:
        if column in numeric:
            continue
        values = sorted(X_raw[column].dropna().astype(str).unique().tolist())
        used = [v for v in values if f"{column}_{v}" in features]
        if used:
            categorical[column] = values
    return {
        "numeric": numeric,
        "booleans": [c for c in numeric if pd.api.types.is_bool_dtype(X_raw[c])],
        "categorical": categorical,
        "features": list(features),
        "medians": {
            f: float(medians[f]) for f in features if f in medians.index and pd.notna(medians[f])
        },
    }


def _inputs(schema: dict) -> List[Dict[str, Any]]:
    limit = PREDICT["max_category_options"]
    numeric = [
        {
            "name": c,
            "kind": "boolean" if c in schema.get("booleans", []) else "number",
            "median": schema["medians"].get(c),
        }
        for c in schema["numeric"]
    ]
    categorical = [
        {"name": c, "kind": "category", "options": values[:limit], "truncated": len(values) > limit}
        for c, values in schema["categorical"].items()
    ]
    return numeric + categorical


def save_model(
    name: str, dataset_id: str, algorithm: str, label: str, cached: dict
) -> Dict[str, Any]:
    entry = cached["models"][algorithm]
    model_id = make_id()
    bundle = {
        "model": entry["_model_object"],
        "scaler": cached.get("scaler"),
        "classes": cached.get("classes") or [],
        "task": cached["task"],
        "target": cached["target"],
        "schema": cached["schema"],
    }
    joblib.dump(bundle, _bundle_path(model_id))
    files.save(_bundle_path(model_id))
    meta = {
        "id": model_id,
        "owner": current_owner.get(),
        "name": name,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset_id": dataset_id,
        "dataset_name": dataset_meta.get(dataset_id, {}).get("name"),
        "algorithm": algorithm,
        "label": label,
        "task": cached["task"],
        "target": cached["target"],
        "classes": bundle["classes"],
        "metrics": {
            k: entry[k] for k in PREDICT["metric_keys"] if isinstance(entry.get(k), (int, float))
        },
        "inputs": _inputs(cached["schema"]),
        "size_kb": round(_bundle_path(model_id).stat().st_size / 1024, 1),
    }
    _meta_path(model_id).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    files.save(_meta_path(model_id))
    return meta


def list_models() -> List[Dict[str, Any]]:
    metas = [json.loads(p.read_text(encoding="utf-8")) for p in MODELS_DIR.glob("*.json")]
    owned = [m for m in metas if m.get("owner", "") == current_owner.get()]
    return sorted(owned, key=lambda m: m["created_at"], reverse=True)


def assign_orphan_models(owner: str) -> None:
    for path in MODELS_DIR.glob("*.json"):
        meta = json.loads(path.read_text(encoding="utf-8"))
        if not meta.get("owner"):
            path.write_text(json.dumps({**meta, "owner": owner}, ensure_ascii=False), encoding="utf-8")
            files.save(path)


def get_meta(model_id: str) -> Optional[Dict[str, Any]]:
    path = _meta_path(model_id)
    if not files.ensure(path):
        return None
    meta = json.loads(path.read_text(encoding="utf-8"))
    return meta if meta.get("owner", "") == current_owner.get() else None


def bundle_file(model_id: str):
    path = _bundle_path(model_id)
    return path if files.ensure(path) else None


def delete_model(model_id: str) -> bool:
    found = False
    if get_meta(model_id) is None:
        return False
    for path in (_bundle_path(model_id), _meta_path(model_id)):
        if path.exists():
            path.unlink()
            files.remove(path)
            found = True
    return found


def encode_inputs(df: pd.DataFrame, schema: dict) -> Tuple[pd.DataFrame, Dict[str, int]]:
    required = schema["numeric"] + list(schema["categorical"])
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Faltan columnas requeridas por el modelo: {', '.join(missing)}.")
    parts: Dict[str, pd.Series] = {}
    for column in schema["numeric"]:
        parts[column] = pd.to_numeric(df[column], errors="coerce")
    for column, values in schema["categorical"].items():
        text = df[column].where(df[column].notna()).astype(object).map(
            lambda v: v if pd.isna(v) else str(v)
        )
        for value in values:
            parts[f"{column}_{value}"] = (text == value).astype(float)
    X = pd.DataFrame(parts, index=df.index).reindex(columns=schema["features"])
    imputed = {c: int(n) for c, n in X[schema["numeric"]].isna().sum().items() if n}
    X = X.fillna(pd.Series(schema["medians"])).fillna(0.0)
    return X.astype(float), imputed


def _evaluate(df: pd.DataFrame, predicted: pd.Series, bundle: dict) -> Optional[Dict[str, Any]]:
    target = bundle["target"]
    if target not in df.columns:
        return None
    from sklearn.metrics import accuracy_score, mean_absolute_error, mean_squared_error, r2_score

    if bundle["task"] == "classification":
        truth = df[target].astype(str)
        mask = df[target].notna() & truth.isin(bundle["classes"])
        if not mask.any():
            return None
        return {"rows": int(mask.sum()),
                "accuracy": round(float(accuracy_score(truth[mask], predicted[mask])), 4)}
    truth = pd.to_numeric(df[target], errors="coerce")
    mask = truth.notna()
    if mask.sum() < 2:
        return None
    return {
        "rows": int(mask.sum()),
        "r2": round(float(r2_score(truth[mask], predicted[mask])), 4),
        "mae": round(float(mean_absolute_error(truth[mask], predicted[mask])), 4),
        "rmse": round(float(np.sqrt(mean_squared_error(truth[mask], predicted[mask]))), 4),
    }


def predict_frame(model_id: str, df: pd.DataFrame) -> Dict[str, Any]:
    path = bundle_file(model_id)
    if path is None:
        raise KeyError(model_id)
    if len(df) == 0:
        raise ValueError("No hay filas para predecir.")
    if len(df) > PREDICT["max_rows"]:
        raise ValueError(f"Se admiten hasta {PREDICT['max_rows']:,} filas por predicción.")

    bundle = joblib.load(path)
    X, imputed = encode_inputs(df, bundle["schema"])
    matrix = X.to_numpy()
    if bundle["scaler"] is not None:
        matrix = bundle["scaler"].transform(matrix)
    model = bundle["model"]
    raw = model.predict(matrix)

    column = unique_name(PREDICT["prediction_column"], df.columns)
    out = pd.DataFrame(index=df.index)
    if bundle["task"] == "classification":
        classes = np.asarray(bundle["classes"], dtype=object)
        out[column] = classes[raw.astype(int)]
        if hasattr(model, "predict_proba"):
            for position, code in enumerate(model.classes_):
                name = unique_name(f"{PREDICT['probability_prefix']}{classes[int(code)]}", df.columns)
                out[name] = model.predict_proba(matrix)[:, position].round(4)
        summary = {str(k): int(v) for k, v in out[column].value_counts().items()}
    else:
        out[column] = np.round(raw.astype(float), 4)
        values = out[column]
        summary = {k: round(float(getattr(values, k)()), 4) for k in ("min", "max", "mean", "median")}

    return {
        "predictions": out,
        "column": column,
        "summary": summary,
        "imputed": imputed,
        "evaluation": _evaluate(df, out[column].astype(str) if bundle["task"] == "classification" else out[column], bundle),
        "inputs": bundle["schema"]["numeric"] + list(bundle["schema"]["categorical"]),
        "target": bundle["target"],
    }
