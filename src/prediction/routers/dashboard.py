"""
routers/dashboard.py — Dashboard con filtros compartidos.

Endpoints:
  GET  /api/v1/dashboard/{id}/schema   ← filtros disponibles y widgets sugeridos
  POST /api/v1/dashboard/{id}/query    ← aplica filtros y calcula los widgets

body keys (query):
  filters : [{column, values?, min?, max?, start?, end?}]
  widgets : [{id, kind, value?, category?, time?, x?, y?, agg?, period?}]
"""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException

from core import geo
from core.config import OPTIONS
from core.store import require_dataset

router = APIRouter()
CONFIG = OPTIONS["dashboard"]
AGGREGATIONS = {a["id"]: a for a in CONFIG["aggregations"]}
PERIODS = {p["id"]: p for p in CONFIG["periods"]}
KINDS = {k["id"]: k for k in CONFIG["kinds"]}
GEO = CONFIG["geo"]


def _num(value) -> float | None:
    if value is None or pd.isna(value) or not np.isfinite(value):
        return None
    return round(float(value), 4)


def _as_dates(df: pd.DataFrame) -> pd.DataFrame:
    rule = CONFIG["date_detect"]
    out = df
    for column in df.columns:
        series = df[column]
        if not (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)):
            continue
        sample = series.dropna().astype(str).head(rule["sample"])
        if sample.empty or not sample.str.contains(rule["pattern"], regex=True).all():
            continue
        parsed = pd.to_datetime(series, errors="coerce")
        if parsed.notna().sum() >= rule["min_ratio"] * series.notna().sum():
            out = out.assign(**{column: parsed})
    return out


def _columns(df: pd.DataFrame) -> Dict[str, List[str]]:
    numeric = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    time = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]
    category = [c for c in df.columns if c not in numeric and c not in time]
    return {"numeric": numeric, "time": time, "category": category}


def _require(df: pd.DataFrame, column: Any, kinds: List[str], groups: Dict[str, List[str]]) -> str:
    if column not in df.columns:
        raise HTTPException(400, f"La columna '{column}' no existe.")
    if not any(column in groups[k] for k in kinds):
        raise HTTPException(400, f"La columna '{column}' no es válida para este widget.")
    return column


def _apply_filters(df: pd.DataFrame, filters: List[dict], groups: Dict[str, List[str]]) -> pd.DataFrame:
    mask = pd.Series(True, index=df.index)
    for item in filters or []:
        column = item.get("column")
        if column not in df.columns:
            raise HTTPException(400, f"La columna '{column}' no existe.")
        series = df[column]
        if column in groups["numeric"]:
            if item.get("min") is not None:
                mask &= series >= float(item["min"])
            if item.get("max") is not None:
                mask &= series <= float(item["max"])
        elif column in groups["time"]:
            if item.get("start"):
                mask &= series >= pd.Timestamp(item["start"])
            if item.get("end"):
                mask &= series < pd.Timestamp(item["end"]) + pd.Timedelta(days=1)
        elif item.get("values"):
            mask &= series.astype(str).isin([str(v) for v in item["values"]])
    return df[mask]


def _aggregate(frame: pd.DataFrame, by, value: str | None, agg: str):
    if agg == "count" or not value:
        return frame.groupby(by, observed=True).size()
    return frame.groupby(by, observed=True)[value].agg(agg)


def _kpi(df, w, groups):
    agg = w.get("agg", CONFIG["default_aggregation"])
    if agg == "count" or not w.get("value"):
        return {"value": int(len(df)), "agg": "count", "label": "Registros"}
    column = _require(df, w["value"], ["numeric"], groups)
    return {"value": _num(getattr(df[column], agg)()), "agg": agg, "label": column}


def _categories(df, w, groups):
    column = _require(df, w.get("category"), ["category"], groups)
    agg = w.get("agg", CONFIG["default_aggregation"])
    value = _require(df, w["value"], ["numeric"], groups) if agg != "count" else None
    series = _aggregate(df.assign(**{column: df[column].astype(str)}), column, value, agg)
    series = series.sort_values(ascending=False).head(int(w.get("top", CONFIG["top_categories"])))
    return {"labels": list(series.index), "values": [_num(v) for v in series.values], "agg": agg, "category": column, "value": value}


def _histogram(df, w, groups):
    column = _require(df, w.get("value"), ["numeric"], groups)
    data = df[column].dropna()
    if data.empty:
        return {"edges": [], "counts": [], "column": column}
    counts, edges = np.histogram(data, bins=int(w.get("bins", CONFIG["bins"])))
    return {"edges": [_num(e) for e in edges], "counts": [int(c) for c in counts], "column": column}


def _line(df, w, groups):
    time = _require(df, w.get("time"), ["time"], groups)
    period = PERIODS.get(w.get("period", CONFIG["default_period"]))
    if not period:
        raise HTTPException(400, "Periodo no válido.")
    agg = w.get("agg", CONFIG["default_aggregation"])
    value = _require(df, w["value"], ["numeric"], groups) if agg != "count" else None
    frame = df.dropna(subset=[time])
    bucket = frame[time].dt.to_period(period["freq"]).dt.start_time
    series = _aggregate(frame.assign(_bucket=bucket), "_bucket", value, agg).sort_index()
    fmt = "%Y-%m-%d" if period["id"] in ("D", "W") else "%Y-%m" if period["id"] == "M" else "%Y"
    return {"labels": [i.strftime(fmt) for i in series.index], "values": [_num(v) for v in series.values],
            "agg": agg, "time": time, "value": value, "period": period["id"]}


def _scatter(df, w, groups):
    x = _require(df, w.get("x"), ["numeric"], groups)
    y = _require(df, w.get("y"), ["numeric"], groups)
    frame = df[[x, y]].dropna()
    limit = CONFIG["scatter_max_points"]
    if len(frame) > limit:
        frame = frame.sample(limit, random_state=0)
    return {"points": [[_num(a), _num(b)] for a, b in frame.itertuples(index=False)], "x": x, "y": y, "total": int(len(df))}


def _find(columns: List[str], names: List[str]) -> str | None:
    wanted = [n.lower() for n in names]
    for column in columns:
        if str(column).lower() in wanted:
            return column
    return None


def _geo_columns(groups: Dict[str, List[str]]) -> Dict[str, str | None]:
    return {
        "lat": _find(groups["numeric"], GEO["lat_names"]),
        "lon": _find(groups["numeric"], GEO["lon_names"]),
        "country": _find(groups["category"], GEO["country_names"]),
    }


def _map_points(df, w, groups):
    lat = _require(df, w.get("lat"), ["numeric"], groups)
    lon = _require(df, w.get("lon"), ["numeric"], groups)
    size = _require(df, w["size"], ["numeric"], groups) if w.get("size") else None
    frame = df[[c for c in dict.fromkeys([lat, lon, size]) if c]].dropna(subset=[lat, lon])
    valid = frame[lat].between(-90, 90) & frame[lon].between(-180, 180)
    frame = frame[valid]
    skipped = int(len(df) - len(frame))
    if len(frame) > GEO["max_points"]:
        frame = frame.sample(GEO["max_points"], random_state=0)
    values = frame[size] if size else pd.Series(1, index=frame.index)
    points = [[_num(a), _num(b), _num(c)] for a, b, c in zip(frame[lon], frame[lat], values)]
    return {"points": points, "lat": lat, "lon": lon, "size": size, "skipped": skipped,
            "min": _num(values.min()) if len(values) else None, "max": _num(values.max()) if len(values) else None}


def _map_country(df, w, groups):
    column = _require(df, w.get("country"), ["category"], groups)
    agg = w.get("agg", CONFIG["default_aggregation"])
    value = _require(df, w["value"], ["numeric"], groups) if agg != "count" else None
    iso, unmatched = geo.resolve(df[column])
    series = _aggregate(df.assign(_iso=iso).dropna(subset=["_iso"]), "_iso", value, agg)
    return {
        "data": [{"name": k, "value": _num(v)} for k, v in series.items()],
        "labels": {k: geo.label(k) for k in series.index},
        "unmatched": unmatched[: GEO["max_unmatched"]],
        "unmatched_total": len(unmatched),
        "agg": agg, "country": column, "value": value,
    }


BUILDERS = {"map_points": _map_points, "map_country": _map_country, "kpi": _kpi, "bar": _categories, "pie": _categories, "histogram": _histogram, "line": _line, "scatter": _scatter}


def _filter_meta(df: pd.DataFrame, groups: Dict[str, List[str]]) -> List[dict]:
    limit = CONFIG["max_filter_options"]
    out = []
    for column in groups["category"]:
        unique = df[column].nunique(dropna=True)
        if 1 < unique <= limit:
            counts = df[column].astype(str).value_counts().head(limit)
            out.append({"column": column, "type": "category", "options": list(counts.index)})
    for column in groups["numeric"]:
        data = df[column].dropna()
        if len(data) and data.min() < data.max():
            out.append({"column": column, "type": "numeric", "min": _num(data.min()), "max": _num(data.max())})
    for column in groups["time"]:
        data = df[column].dropna()
        if len(data):
            out.append({"column": column, "type": "time", "min": data.min().strftime("%Y-%m-%d"), "max": data.max().strftime("%Y-%m-%d")})
    return out


def _suggested(groups: Dict[str, List[str]]) -> List[dict]:
    found = _geo_columns(groups)
    groups = {**groups, "numeric": [c for c in groups["numeric"] if c not in (found["lat"], found["lon"])]}
    widgets: List[dict] = [{"kind": "kpi", "agg": "count"}]
    for column in groups["numeric"][: max(CONFIG["default_kpis"] - 1, 0)]:
        widgets.append({"kind": "kpi", "value": column, "agg": "mean"})
    charts: List[dict] = []
    if groups["time"]:
        charts.append({"kind": "line", "time": groups["time"][0], "agg": "count"})
    if groups["category"]:
        charts.append({"kind": "bar", "category": groups["category"][0], "agg": "count"})
    if groups["numeric"]:
        charts.append({"kind": "histogram", "value": groups["numeric"][0]})
    if len(groups["category"]) > 1:
        charts.append({"kind": "pie", "category": groups["category"][1], "agg": "count"})
    if len(groups["numeric"]) > 1:
        charts.append({"kind": "scatter", "x": groups["numeric"][0], "y": groups["numeric"][1]})
    charts = charts[: CONFIG["default_charts"]]
    if found["lat"] and found["lon"]:
        charts.append({"kind": "map_points", "lat": found["lat"], "lon": found["lon"]})
    if found["country"]:
        charts.append({"kind": "map_country", "country": found["country"], "agg": "count"})
    return widgets + charts


@router.get("/dashboard/{dataset_id}/schema")
async def schema(dataset_id: str):
    df = _as_dates(require_dataset(dataset_id))
    groups = _columns(df)
    return {"columns": groups, "filters": _filter_meta(df, groups), "suggested": _suggested(groups), "geo": _geo_columns(groups), "total": int(len(df))}


@router.post("/dashboard/{dataset_id}/query")
async def query(dataset_id: str, body: Dict[str, Any]):
    df = _as_dates(require_dataset(dataset_id))
    groups = _columns(df)
    widgets = body.get("widgets") or []
    if len(widgets) > CONFIG["max_widgets"]:
        raise HTTPException(400, f"El máximo de widgets es {CONFIG['max_widgets']}.")
    try:
        filtered = _apply_filters(df, body.get("filters"), groups)
        results = {}
        for w in widgets:
            kind = w.get("kind")
            if kind not in BUILDERS:
                raise HTTPException(400, f"Tipo de widget no válido: {kind}.")
            if w.get("agg", "count") not in AGGREGATIONS:
                raise HTTPException(400, "Agregación no válida.")
            results[w["id"]] = BUILDERS[kind](filtered, w, groups)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(400, f"Parámetros no válidos: {exc}")
    return {"rows": int(len(filtered)), "total": int(len(df)), "results": results}
