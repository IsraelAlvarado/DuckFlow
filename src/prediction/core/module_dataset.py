"""
core/module_dataset.py — Convierte los registros de un módulo en un dataset analizable.
"""
from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
from fastapi import HTTPException

from core.config import OPTIONS
from core.store import register

CONFIG = OPTIONS["module_dataset"]


def publish(name: str, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        raise HTTPException(400, CONFIG["empty"])
    df = pd.DataFrame(rows).drop(columns=[c for c in CONFIG["drop_columns"] if c in rows[0]])
    for column in df.columns:
        if df[column].dtype == object:
            df[column] = df[column].replace("", None)
    return register(df, f"{name}.csv")
