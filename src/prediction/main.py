"""
main.py — Application entry point.
"""
from __future__ import annotations

import io
import sys
from contextlib import asynccontextmanager
from pathlib import Path

_PKG_DIR = Path(__file__).resolve().parent
if str(_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(_PKG_DIR))

import pandas as pd
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from core import auth as auth_core
from core.deps import current_user, require_role
from core.model_store import assign_orphan_models
from core import files as files_core
from core.store import assign_orphans, load_all
from routers import (
    clean,
    code,
    cluster,
    dashboard,
    assistant,
    auth,
    models,
    datasets,
    eda,
    export_analysis,
    kaggle,
    merge,
    lab,
    primary,
    reception,
    sql,
    storage,
    stats,
    teams,
    train,
    transform,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    files_core.restore()
    load_all()
    admin = auth_core.bootstrap() if auth_core.enabled() else None
    if admin is None and auth_core.enabled() and auth_core.count_users():
        admin = next(u['username'] for u in auth_core.list_users() if u['role'] == 'admin')
    if admin:
        assign_orphans(admin)
        assign_orphan_models(admin)
    yield
    files_core.flush()


app = FastAPI(
    title="Universal Data Analyzer API",
    version="2.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

PREFIX = "/api/v1"

USER = [Depends(current_user)]
ADMIN = [Depends(require_role("admin"))]
RESTRICTED = set(auth_core.CONFIG["admin_routes"])

app.include_router(auth.router, prefix=PREFIX)
for name, module in (
    ("datasets", datasets), ("eda", eda), ("clean", clean), ("merge", merge),
    ("transform", transform), ("sql", sql), ("code", code), ("stats", stats),
    ("kaggle", kaggle), ("export_analysis", export_analysis), ("cluster", cluster),
    ("dashboard", dashboard), ("assistant", assistant), ("models", models),
    ("teams", teams), ("storage", storage), ("reception", reception), ("lab", lab), ("primary", primary),
    ("train", train),  # train al final por /train/models
):
    app.include_router(module.router, prefix=PREFIX, dependencies=ADMIN if name in RESTRICTED else USER)


@app.post("/api/v1/analyze", dependencies=USER)
async def analyze_legacy(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "El archivo debe ser CSV.")
    contents = await file.read()
    df = pd.read_csv(io.BytesIO(contents))
    if df.empty:
        raise HTTPException(400, "El conjunto de datos esta vacio.")

    numeric_cols     = df.select_dtypes(include="number").columns.tolist()
    categorical_cols = df.select_dtypes(include=["object", "category"]).columns.tolist()
    chart_data = []
    if categorical_cols and numeric_cols:
        cat, num = categorical_cols[0], numeric_cols[0]
        top = df.groupby(cat)[num].sum().nlargest(5)
        chart_data = [{"name": str(k), "value": float(v)} for k, v in top.items()]

    return {
        "filename":                  file.filename,
        "total_rows":                len(df),
        "total_features":            len(df.columns),
        "numeric_columns_count":     len(numeric_cols),
        "categorical_columns_count": len(categorical_cols),
        "target_metric_name":        numeric_cols[0]     if numeric_cols     else "N/A",
        "target_category_name":      categorical_cols[0] if categorical_cols else "N/A",
        "chart_data":                chart_data,
    }