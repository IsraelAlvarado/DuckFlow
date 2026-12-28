"""
core/lab.py — Laboratorio: muestras, resultados por método, evaluación contra límites y trazabilidad.

Los campos, límites y cálculos de cada método se definen en options.yaml (laboratory.methods).
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from core import reception
from core.config import OPTIONS
from core.database import Database

CONFIG = OPTIONS["laboratory"]
MSG = CONFIG["messages"]
METHODS: Dict[str, Dict[str, Any]] = CONFIG["methods"]
DATE_FORMAT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
SAMPLE_COLUMNS = (
    "id, code, method, source_area, reception_id, lot, material, sampled_at, delivered_by, notes, status, "
    "conclusion, created_by, created_at, updated_at"
)
_database: Optional[Database] = None


def _sqlite_setup(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS lab_samples (
            id TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE, method TEXT NOT NULL, source_area TEXT NOT NULL,
            reception_id TEXT, lot TEXT NOT NULL, material TEXT NOT NULL DEFAULT '', sampled_at TEXT NOT NULL,
            delivered_by TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending',
            conclusion TEXT NOT NULL DEFAULT '', created_by TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS lab_samples_method ON lab_samples (method, status);
        CREATE INDEX IF NOT EXISTS lab_samples_lot ON lab_samples (lot);
        CREATE TABLE IF NOT EXISTS lab_results (
            sample_id TEXT PRIMARY KEY, data TEXT NOT NULL, computed TEXT NOT NULL, checks TEXT NOT NULL,
            analyst TEXT NOT NULL DEFAULT '', analyzed_at TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS lab_events (
            id TEXT PRIMARY KEY, sample_id TEXT NOT NULL, username TEXT NOT NULL DEFAULT '', action TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS lab_events_sample ON lab_events (sample_id, created_at);
        """
    )


def db() -> Database:
    global _database
    if _database is None:
        default = Path(os.getenv("DB_PATH", "data/catalog.sqlite")).with_name("lab.sqlite")
        _database = Database(lambda: Path(os.getenv("LAB_DB_PATH", str(default))), _sqlite_setup)
    return _database


def public_config() -> Dict[str, Any]:
    keys = ("source_areas", "delete_roles", "list_limit", "defect_types", "methods")
    return {key: CONFIG[key] for key in keys}


def _now() -> str:
    return datetime.now(ZoneInfo(CONFIG["timezone"])).strftime("%Y-%m-%dT%H:%M")


def _method(name: str) -> Dict[str, Any]:
    if name not in METHODS:
        raise HTTPException(400, MSG["bad_method"])
    return METHODS[name]


def _field(cfg: Dict[str, Any], key: str) -> Dict[str, Any]:
    return next(f for f in cfg["fields"] if f["key"] == key)


# ---------- Evaluación ----------

def _number(field: Dict[str, Any], raw: Any) -> Optional[float]:
    if raw in (None, ""):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise HTTPException(400, MSG["bad_number"].format(field=field["key"]))
    low, high = field.get("min_value"), field.get("max_value")
    if (low is not None and value < low) or (high is not None and value > high):
        raise HTTPException(400, MSG["out_of_range"].format(field=field["key"]))
    if field.get("integer"):
        if value != int(value):
            raise HTTPException(400, MSG["bad_number"].format(field=field["key"]))
        return int(value)
    return value


def _defects(raw: Any) -> Dict[str, int]:
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        raise HTTPException(400, MSG["bad_defects"])
    out: Dict[str, int] = {}
    for key, count in raw.items():
        if key not in CONFIG["defect_types"]:
            raise HTTPException(400, MSG["bad_defects"])
        try:
            amount = int(count or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, MSG["bad_defects"])
        if amount < 0:
            raise HTTPException(400, MSG["bad_defects"])
        if amount:
            out[key] = amount
    return out


def _clean(cfg: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    values: Dict[str, Any] = {}
    for field in cfg["fields"]:
        key, raw = field["key"], data.get(field["key"])
        kind = field["type"]
        if kind == "number":
            value = _number(field, raw)
        elif kind == "select":
            value = str(raw).strip() if raw not in (None, "") else None
            if value is not None and value not in field["options"]:
                raise HTTPException(400, MSG["bad_option"].format(field=key))
        elif kind == "bool":
            value = None if raw in (None, "") else bool(raw)
        elif kind == "defects":
            value = _defects(raw)
        else:
            value = str(raw or "").strip()[:500] or None
        if value is not None and value != {}:
            values[key] = value
    return values


def _calc_size(values: Dict[str, Any], out: Dict[str, Any]) -> None:
    weight, units = values.get("sample_weight_lb"), values.get("sample_units")
    if not (weight and units):
        return
    per_lb = units / weight
    out["count_per_lb"] = round(per_lb, 1)
    rounded = round(per_lb)
    for size in CONFIG["sizes"]:
        if size["min"] <= rounded <= size["max"]:
            out["size"] = size["label"]
            break


def _calc_defects(values: Dict[str, Any], out: Dict[str, Any]) -> None:
    total = sum((values.get("defects") or {}).values())
    out["defects_units"] = total
    if values.get("sample_units"):
        out["defects_percent"] = round(total / values["sample_units"] * 100, 2)


def _calc_protein(values: Dict[str, Any], out: Dict[str, Any]) -> None:
    if values.get("nitrogen_pct") is not None and values.get("protein_pct") is None:
        out["protein_pct"] = round(values["nitrogen_pct"] * CONFIG["protein_factor"], 2)


def _calc_knudsen(values: Dict[str, Any], out: Dict[str, Any]) -> None:
    weight, volume = values.get("sample_weight_g"), values.get("titrant_ml")
    normality = values.get("normality") or _field(METHODS["knudsen"], "normality").get("default")
    if weight and volume is not None and normality and values.get("salt_pct") is None:
        out["salt_pct"] = round(volume * normality * 5.844 / weight, 3)


CALCULATORS: Dict[str, Callable[[Dict[str, Any], Dict[str, Any]], None]] = {
    "size": _calc_size, "defects": _calc_defects, "protein": _calc_protein, "knudsen": _calc_knudsen,
}


def _applies(field: Dict[str, Any], values: Dict[str, Any]) -> bool:
    rule = field.get("when")
    if not rule:
        return True
    current = values.get(rule["field"])
    return current not in rule.get("not_in", []) if "not_in" in rule else current in rule.get("in", [current])


def _limits(field: Dict[str, Any], values: Dict[str, Any]) -> Dict[str, Any]:
    limit = field.get("limit") or {}
    if "by" in limit:
        return limit["by"]["rules"].get(values.get(limit["by"]["field"]), {})
    return limit


def _check(field: Dict[str, Any], value: Any, values: Dict[str, Any]) -> Dict[str, Any]:
    kind = field["type"]
    if kind in ("number", "defects"):
        limit = _limits(field, values)
        low, high = limit.get("min"), limit.get("max")
        failed = (low is not None and value < low) or (high is not None and value > high)
        has_limit = low is not None or high is not None
        return {"status": "fail" if failed else ("ok" if has_limit else "info"), "min": low, "max": high}
    if kind == "select":
        return {"status": "fail" if value in field.get("fail_values", []) else "ok"}
    if kind == "bool" and "fail_when" in field:
        return {"status": "fail" if value == field["fail_when"] else "ok"}
    return {"status": "info"}


def evaluate(method: str, data: Dict[str, Any]) -> Dict[str, Any]:
    cfg = _method(method)
    values = _clean(cfg, data or {})
    computed: Dict[str, Any] = {}
    for name in cfg.get("calc", []):
        CALCULATORS[name](values, computed)
    checks: Dict[str, Any] = {}
    missing: List[str] = []
    filled = 0
    for field in cfg["fields"]:
        key = field["key"]
        if not _applies(field, values):
            continue
        value = values.get(key)
        if field["type"] == "defects":
            value = computed.get("defects_percent")
        elif value is None:
            value = computed.get(key)
        if value is None:
            if field.get("required"):
                missing.append(key)
            continue
        if field["type"] != "text" and key != "observations":
            filled += 1
        checks[key] = _check(field, value, values)
    if filled < cfg.get("min_filled", 0):
        missing.append("*")
    failed = any(c["status"] == "fail" for c in checks.values())
    conclusion = "incomplete" if missing else ("non_compliant" if failed else "compliant")
    return {"values": values, "computed": computed, "checks": checks, "missing": missing, "conclusion": conclusion}


# ---------- Muestras ----------

def _event(sample_id: str, username: str, action: str, detail: str = "") -> None:
    db().execute(
        "INSERT INTO lab_events (id, sample_id, username, action, detail) VALUES (?, ?, ?, ?, ?)",
        [uuid.uuid4().hex[:12], sample_id, username, action, detail[:500]],
    )


def _new_code(method: str, moment: str) -> str:
    day = moment[:10]
    prefix = METHODS[method]["prefix"]
    count = db().one("SELECT COUNT(*) AS n FROM lab_samples WHERE method = ? AND sampled_at LIKE ?", [method, f"{day}%"])["n"]
    year, month, date = day.split("-")
    while True:
        count += 1
        code = CONFIG["code_pattern"].format(
            prefix=prefix, yy=year[2:], yyyy=year, mm=month, dd=date, seq=str(count).zfill(CONFIG["seq_digits"])
        )
        if not db().one("SELECT 1 AS x FROM lab_samples WHERE code = ?", [code]):
            return code


def create_sample(user: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
    method = str(body.get("method") or "")
    _method(method)
    source = str(body.get("source_area") or "")
    if source not in CONFIG["source_areas"]:
        raise HTTPException(400, MSG["bad_source"])
    sampled_at = str(body.get("sampled_at") or _now())
    if not DATE_FORMAT.match(sampled_at):
        raise HTTPException(400, MSG["bad_date"])
    lot, material, reception_id = str(body.get("lot") or "").strip(), str(body.get("material") or "").strip(), None
    if body.get("reception_id"):
        try:
            record = reception.get(str(body["reception_id"]))
        except HTTPException:
            raise HTTPException(404, MSG["reception_not_found"])
        reception_id, lot, material = record["id"], record["lot"], record["material"]
    if not lot:
        raise HTTPException(400, MSG["need_lot"])
    sample_id = uuid.uuid4().hex[:12]
    code = _new_code(method, sampled_at)
    db().execute(
        "INSERT INTO lab_samples (id, code, method, source_area, reception_id, lot, material, sampled_at, delivered_by, "
        "notes, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [sample_id, code, method, source, reception_id, lot[:40], material[:100], sampled_at,
         str(body.get("delivered_by") or user["username"]).strip()[:60], str(body.get("notes") or "").strip()[:500],
         user["username"]],
    )
    _event(sample_id, user["username"], "created", f"{source} | {lot}")
    return get_sample(sample_id)["sample"]


def _sample(sample_id: str) -> Dict[str, Any]:
    row = db().one(f"SELECT {SAMPLE_COLUMNS} FROM lab_samples WHERE id = ?", [sample_id])
    if not row:
        raise HTTPException(404, MSG["not_found"])
    return row


def get_sample(sample_id: str) -> Dict[str, Any]:
    sample = _sample(sample_id)
    result = db().one("SELECT data, computed, checks, analyst, analyzed_at FROM lab_results WHERE sample_id = ?", [sample_id])
    if result:
        result = {**result, **{k: json.loads(result[k]) for k in ("data", "computed", "checks")}}
    events = db().all(
        f"SELECT username, action, detail, created_at FROM lab_events WHERE sample_id = ? "
        f"ORDER BY created_at, {db().row_tiebreak}", [sample_id])
    linked = None
    if sample["reception_id"]:
        try:
            linked = reception.get(sample["reception_id"])
        except HTTPException:
            linked = None
    return {"sample": sample, "result": result, "events": events, "reception": linked}


def save_result(user: Dict[str, Any], sample_id: str, body: Dict[str, Any]) -> Dict[str, Any]:
    sample = _sample(sample_id)
    evaluation = evaluate(sample["method"], body.get("data") or {})
    if evaluation["missing"]:
        names = ", ".join(k for k in evaluation["missing"] if k != "*") or "*"
        raise HTTPException(400, MSG["missing"].format(fields=names))
    analyzed_at = str(body.get("analyzed_at") or _now())
    if not DATE_FORMAT.match(analyzed_at):
        raise HTTPException(400, MSG["bad_date"])
    analyst = str(body.get("analyst") or user["username"]).strip()[:60]
    existed = db().one("SELECT 1 AS x FROM lab_results WHERE sample_id = ?", [sample_id])
    payload = [json.dumps(evaluation["values"], ensure_ascii=False), json.dumps(evaluation["computed"]),
               json.dumps(evaluation["checks"]), analyst, analyzed_at]
    if existed:
        db().execute(
            "UPDATE lab_results SET data = ?, computed = ?, checks = ?, analyst = ?, analyzed_at = ?, "
            "updated_at = CURRENT_TIMESTAMP WHERE sample_id = ?", payload + [sample_id])
    else:
        db().execute(
            "INSERT INTO lab_results (data, computed, checks, analyst, analyzed_at, sample_id) VALUES (?, ?, ?, ?, ?, ?)",
            payload + [sample_id])
    db().execute(
        "UPDATE lab_samples SET status = 'completed', conclusion = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        [evaluation["conclusion"], sample_id])
    _event(sample_id, user["username"], "result_updated" if existed else "result_saved", evaluation["conclusion"])
    return get_sample(sample_id)


def delete_sample(sample_id: str) -> None:
    _sample(sample_id)
    for table, column in (("lab_events", "sample_id"), ("lab_results", "sample_id"), ("lab_samples", "id")):
        db().execute(f"DELETE FROM {table} WHERE {column} = ?", [sample_id])


def listing(method: str, status: str, date_from: str, date_to: str, query: str, limit: int) -> Dict[str, Any]:
    where: List[str] = []
    args: List[Any] = []
    for column, value in (("method", method), ("status", status)):
        if value:
            where.append(f"{column} = ?")
            args.append(value)
    if date_from:
        where.append("sampled_at >= ?")
        args.append(f"{date_from[:10]}T00:00")
    if date_to:
        where.append("sampled_at <= ?")
        args.append(f"{date_to[:10]}T23:59")
    term = re.sub(r"[%_]", "", query or "").strip()
    if term:
        where.append("(code LIKE ? OR lot LIKE ? OR material LIKE ?)")
        args.extend([f"%{term}%"] * 3)
    clause = f" WHERE {' AND '.join(where)}" if where else ""
    limit = max(1, min(limit or CONFIG["list_limit"], CONFIG["max_limit"]))
    rows = db().all(
        f"SELECT {SAMPLE_COLUMNS} FROM lab_samples{clause} ORDER BY sampled_at DESC, created_at DESC LIMIT {limit}", args)
    total = db().one(f"SELECT COUNT(*) AS n FROM lab_samples{clause}", args)["n"]
    return {"items": rows, "total": total}


def summary() -> Dict[str, Any]:
    out = {name: {"pending": 0, "completed": 0, "non_compliant": 0} for name in METHODS}
    for row in db().all("SELECT method, status, conclusion, COUNT(*) AS n FROM lab_samples GROUP BY method, status, conclusion"):
        bucket = out.get(row["method"])
        if bucket is None:
            continue
        bucket["pending" if row["status"] == "pending" else "completed"] += row["n"]
        if row["conclusion"] == "non_compliant":
            bucket["non_compliant"] += row["n"]
    return out


def dataset_rows(method: str) -> List[Dict[str, Any]]:
    _method(method)
    samples = db().all(f"SELECT {SAMPLE_COLUMNS} FROM lab_samples WHERE method = ? ORDER BY sampled_at", [method])
    results = {row["sample_id"]: row for row in db().all("SELECT * FROM lab_results")}
    rows: List[Dict[str, Any]] = []
    for sample in samples:
        row = {**sample, "analyst": None, "analyzed_at": None}
        result = results.get(sample["id"])
        if result:
            data = json.loads(result["data"])
            for key, value in (data.pop("defects", None) or {}).items():
                row[f"defect_{key}_units"] = value
            row.update(data)
            row.update({f"calc_{k}": v for k, v in json.loads(result["computed"]).items()})
            row.update(analyst=result["analyst"], analyzed_at=result["analyzed_at"])
        rows.append(row)
    return rows
