"""
core/cleaning.py — Normalización de valores vacíos y reemplazo de valores en el dataset.
"""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from core.config import OPTIONS

CONFIG = OPTIONS["clean"]["values"]
ALL = CONFIG["all_columns"]


def _targets(df: pd.DataFrame, columns: Any) -> List[str]:
    if columns in (ALL, None, [ALL]):
        return list(df.columns)
    wanted = [columns] if isinstance(columns, str) else list(columns)
    return [c for c in wanted if c in df.columns]


def _text(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip()


def empty_as_null(df: pd.DataFrame, spec: Dict[str, Any]) -> int:
    tokens = {str(t).strip().lower() for t in spec.get("tokens", CONFIG["empty_tokens"])}
    changed = 0
    for col in _targets(df, spec.get("columns", ALL)):
        series = df[col]
        mask = series.notna() & _text(series).str.lower().isin(tokens)
        if mask.any():
            df[col] = series.astype(object).mask(mask, np.nan)
            changed += int(mask.sum())
        if spec.get("infer_numeric", CONFIG["infer_numeric"]) and not pd.api.types.is_numeric_dtype(df[col]):
            converted = pd.to_numeric(df[col], errors="coerce")
            if converted.notna().sum() == df[col].notna().sum() and df[col].notna().any():
                df[col] = converted
    return changed


def replace_values(df: pd.DataFrame, rules: List[Dict[str, Any]]) -> List[str]:
    log: List[str] = []
    for rule in rules:
        find = str(rule.get("find", "")).strip()
        match = rule.get("match", CONFIG["match_modes"][0]["id"])
        replacement = rule.get("replace")
        if replacement in ("", None):
            replacement = None
        total = 0
        for col in _targets(df, rule.get("column", ALL)):
            series = df[col]
            text = _text(series)
            mask = series.notna() & (text.str.contains(find, regex=False) if match == "contains" else text == find)
            if not mask.any():
                continue
            value: Any = replacement
            if replacement is not None and pd.api.types.is_numeric_dtype(series):
                numeric = pd.to_numeric(pd.Series([replacement]), errors="coerce").iloc[0]
                value = numeric if pd.notna(numeric) else replacement
            df[col] = series.mask(mask) if replacement is None else series.astype(object).mask(mask, value)
            total += int(mask.sum())
        label = "nulo" if replacement is None else repr(replacement)
        log.append(f"Valores '{find}' reemplazados por {label} en '{rule.get('column', ALL)}': {total} celdas.")
    return log


def fill_nulls(df: pd.DataFrame, fill: Dict[str, Any]) -> List[str]:
    method = fill.get("method", "value")
    log: List[str] = []
    for col in _targets(df, fill.get("column")):
        series = df[col]
        numeric = pd.api.types.is_numeric_dtype(series)
        if method in ("mean", "median") and not numeric:
            log.append(f"'{col}' omitida: el método '{method}' solo aplica a columnas numéricas.")
            continue
        if series.isna().all() and method in ("mode", "mean", "median"):
            log.append(f"'{col}' omitida: todos sus valores son nulos.")
            continue
        if method == "mean":
            df[col] = series.fillna(series.mean())
        elif method == "median":
            df[col] = series.fillna(series.median())
        elif method == "mode":
            df[col] = series.fillna(series.mode().iloc[0])
        elif method == "ffill":
            df[col] = series.ffill()
        elif method == "bfill":
            df[col] = series.bfill()
        else:
            value = fill.get("value", "")
            if numeric:
                converted = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
                if pd.isna(converted):
                    log.append(f"'{col}' omitida: el valor '{value}' no es numérico.")
                    continue
                value = converted
            df[col] = series.fillna(value)
        log.append(f"Nulos en '{col}' rellenados con método '{method}'.")
    return log
