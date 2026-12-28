"""
core/primary.py — Procesos primarios: registros de control por sala y módulo (temperatura, talla, uniformidad y defectos).
"""
from __future__ import annotations

import os
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from core.config import OPTIONS
from core.database import Database

CONFIG = OPTIONS["primary"]
MSG = CONFIG["messages"]
FLAGS: Dict[str, List[str]] = OPTIONS["flags"]
SIZES = [item["label"] for item in OPTIONS["laboratory"]["sizes"]]
TYPES = {item["id"]: item["group"] for item in CONFIG["product_types"]}
ROOMS = {room["id"]: room["modules"] for room in CONFIG["rooms"]}
DATE_FORMAT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
TEMPERATURES = ["temp_whole", "temp_tail", "temp_peeled", "temp_hopper", "temp_ambient"]
NUMBERS = {"uniformity": (0, 10), "chlorine_ppm": (0, 1000), **{key: (-50, 100) for key in TEMPERATURES}}
TEXTS = ("lot", "production_order", "room", "module", "shift", "thermometer", "analyst", "product_type", "size",
         "corrective_action", "observations")
RESULT = ("defects_units", "defects_pct", "conclusion")
COLUMNS = (
    "id, recorded_at, lot, production_order, shift, room, module, thermometer, analyst, product_type, size, uniformity, "
    "temp_whole, temp_tail, temp_peeled, temp_hopper, temp_ambient, chlorine_ppm, sample_units, defects_units, defects_pct, "
    "cert_asc, cert_bap, sulfite, contamination_free, corrective_action, observations, conclusion, created_by, created_at, updated_at"
)
_database: Optional[Database] = None


def _sqlite_setup(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS primary_records (
            id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, lot TEXT NOT NULL, production_order TEXT NOT NULL DEFAULT '',
            shift TEXT NOT NULL DEFAULT '', room TEXT NOT NULL DEFAULT '', module TEXT NOT NULL DEFAULT '',
            thermometer TEXT NOT NULL DEFAULT '', analyst TEXT NOT NULL DEFAULT '', product_type TEXT NOT NULL DEFAULT '',
            size TEXT NOT NULL DEFAULT '', uniformity REAL, temp_whole REAL, temp_tail REAL, temp_peeled REAL,
            temp_hopper REAL, temp_ambient REAL, chlorine_ppm REAL, sample_units INTEGER, defects_units INTEGER,
            defects_pct REAL, cert_asc TEXT NOT NULL DEFAULT '', cert_bap TEXT NOT NULL DEFAULT '',
            sulfite TEXT NOT NULL DEFAULT '', contamination_free TEXT NOT NULL DEFAULT '',
            corrective_action TEXT NOT NULL DEFAULT '', observations TEXT NOT NULL DEFAULT '',
            conclusion TEXT NOT NULL DEFAULT '', created_by TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS primary_records_time ON primary_records (recorded_at);
        CREATE INDEX IF NOT EXISTS primary_records_lot ON primary_records (lot);
        CREATE TABLE IF NOT EXISTS primary_defects (
            record_id TEXT NOT NULL, defect TEXT NOT NULL, units INTEGER NOT NULL, pct REAL, max_pct REAL,
            PRIMARY KEY (record_id, defect)
        );
        """
    )


def db() -> Database:
    global _database
    if _database is None:
        default = Path(os.getenv("DB_PATH", "data/catalog.sqlite")).with_name("primary.sqlite")
        _database = Database(lambda: Path(os.getenv("PRIMARY_DB_PATH", str(default))), _sqlite_setup)
    return _database


def public_config() -> Dict[str, Any]:
    keys = ("delete_roles", "list_limit", "required", "shifts", "rooms", "product_types", "uniformity_max",
            "temperature", "defects")
    return {key: CONFIG[key] for key in keys} | {"sizes": SIZES, "flags": FLAGS}


def now_local() -> str:
    return datetime.now(ZoneInfo(CONFIG["timezone"])).strftime("%Y-%m-%dT%H:%M")


def _number(key: str, raw: Any) -> Optional[float]:
    if raw in (None, ""):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise HTTPException(400, MSG["bad_number"].format(field=key))
    low, high = NUMBERS[key]
    if not low <= value <= high:
        raise HTTPException(400, MSG["out_of_range"].format(field=key))
    return value


def _clean(body: Dict[str, Any]) -> Dict[str, Any]:
    data: Dict[str, Any] = {key: str(body.get(key) or "").strip()[:500 if key in ("corrective_action", "observations") else 60] for key in TEXTS}
    data["recorded_at"] = str(body.get("recorded_at") or now_local())
    if not DATE_FORMAT.match(data["recorded_at"]):
        raise HTTPException(400, MSG["bad_date"])
    checks = (("shift", CONFIG["shifts"]), ("room", list(ROOMS)), ("product_type", list(TYPES)), ("size", SIZES))
    for key, options in checks:
        if data[key] and data[key] not in options:
            raise HTTPException(400, MSG["bad_option"].format(field=key))
    if data["room"] and data["module"]:
        if not data["module"].isdigit() or not 1 <= int(data["module"]) <= ROOMS[data["room"]]:
            raise HTTPException(400, MSG["bad_option"].format(field="module"))
    for key, options in FLAGS.items():
        data[key] = str(body.get(key) or "").strip()
        if data[key] and data[key] not in options:
            raise HTTPException(400, MSG["bad_option"].format(field=key))
    for key in NUMBERS:
        data[key] = _number(key, body.get(key))
    raw_units = body.get("sample_units")
    try:
        data["sample_units"] = int(raw_units) if raw_units not in (None, "") else None
    except (TypeError, ValueError):
        raise HTTPException(400, MSG["bad_number"].format(field="sample_units"))
    if data["sample_units"] is not None and not 1 <= data["sample_units"] <= CONFIG["max_sample_units"]:
        raise HTTPException(400, MSG["out_of_range"].format(field="sample_units"))
    defects = body.get("defects") or {}
    group = TYPES.get(data["product_type"])
    allowed = {item["id"] for item in CONFIG["defects"].get(group, [])}
    if not isinstance(defects, dict):
        raise HTTPException(400, MSG["bad_defects"])
    data["defects"] = {}
    for key, count in defects.items():
        try:
            amount = int(count or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, MSG["bad_defects"])
        if key not in allowed or amount < 0:
            raise HTTPException(400, MSG["bad_defects"])
        if amount:
            data["defects"][key] = amount
    return data


def evaluate(body: Dict[str, Any]) -> Dict[str, Any]:
    data = _clean(body)
    group = TYPES.get(data["product_type"])
    checks: Dict[str, Dict[str, Any]] = {}
    low, high = CONFIG["temperature"]["min"], CONFIG["temperature"]["max"]
    for key in CONFIG["temperature"]["controlled"]:
        if data[key] is not None:
            checks[key] = {"status": "ok" if low <= data[key] <= high else "fail", "min": low, "max": high}
    limit = CONFIG["uniformity_max"].get(group)
    if data["uniformity"] is not None and limit is not None:
        checks["uniformity"] = {"status": "ok" if data["uniformity"] <= limit else "fail", "max": limit}
    if data["contamination_free"]:
        checks["contamination_free"] = {"status": "ok" if data["contamination_free"] == "yes" else "fail"}
    units = sum(data["defects"].values())
    computed: Dict[str, Any] = {"defects_units": units}
    defects: Dict[str, Dict[str, Any]] = {}
    if units and not data["sample_units"]:
        raise HTTPException(400, MSG["need_units"])
    if data["sample_units"]:
        if units > data["sample_units"]:
            raise HTTPException(400, MSG["over_units"])
        computed["defects_pct"] = round(units * 100 / data["sample_units"], 2)
        for item in CONFIG["defects"].get(group, []):
            count = data["defects"].get(item["id"], 0)
            pct = round(count * 100 / data["sample_units"], 2)
            defects[item["id"]] = {"units": count, "pct": pct, "max": item["max"], "status": "ok" if pct <= item["max"] else "fail"}
    missing = [key for key in CONFIG["required"] if not data.get(key)]
    failed = any(item["status"] == "fail" for item in (*checks.values(), *defects.values()))
    conclusion = "non_compliant" if failed else "incomplete" if missing else "compliant"
    return {"data": data, "computed": computed, "checks": checks, "defects": defects, "missing": missing, "conclusion": conclusion}


def _defect_rows(record_id: str) -> List[Dict[str, Any]]:
    return db().all("SELECT defect, units, pct, max_pct FROM primary_defects WHERE record_id = ? ORDER BY defect", [record_id])


def get(record_id: str) -> Dict[str, Any]:
    row = db().one(f"SELECT {COLUMNS} FROM primary_records WHERE id = ?", [record_id])
    if not row:
        raise HTTPException(404, MSG["not_found"])
    return {**row, "defects": {item["defect"]: item["units"] for item in _defect_rows(record_id)}}


def _save(record_id: str, user: Dict[str, Any], body: Dict[str, Any], creating: bool) -> Dict[str, Any]:
    result = evaluate(body)
    data = result["data"]
    if result["missing"]:
        raise HTTPException(400, MSG["missing"].format(fields=", ".join(result["missing"])))
    values = {key: data[key] for key in (*TEXTS, "recorded_at", *NUMBERS, "sample_units", *FLAGS)}
    values.update(defects_units=result["computed"]["defects_units"], defects_pct=result["computed"].get("defects_pct"),
                  conclusion=result["conclusion"])
    names = list(values)
    if creating:
        db().execute(
            f"INSERT INTO primary_records (id, created_by, {', '.join(names)}) VALUES (?, ?, {', '.join('?' * len(names))})",
            [record_id, user["username"], *values.values()])
    else:
        db().execute(
            f"UPDATE primary_records SET {', '.join(f'{n} = ?' for n in names)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            [*values.values(), record_id])
        db().execute("DELETE FROM primary_defects WHERE record_id = ?", [record_id])
    for key, info in result["defects"].items():
        if info["units"]:
            db().execute("INSERT INTO primary_defects (record_id, defect, units, pct, max_pct) VALUES (?, ?, ?, ?, ?)",
                         [record_id, key, info["units"], info["pct"], info["max"]])
    return get(record_id)


def create(user: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
    return _save(uuid.uuid4().hex[:12], user, body, True)


def update(user: Dict[str, Any], record_id: str, body: Dict[str, Any]) -> Dict[str, Any]:
    current = get(record_id)
    return _save(record_id, user, {**current, **body}, False)


def delete(record_id: str) -> None:
    get(record_id)
    for table, column in (("primary_defects", "record_id"), ("primary_records", "id")):
        db().execute(f"DELETE FROM {table} WHERE {column} = ?", [record_id])


def listing(date_from: str, date_to: str, query: str, room: str, conclusion: str, limit: int) -> Dict[str, Any]:
    where: List[str] = []
    args: List[Any] = []
    for column, value in (("room", room), ("conclusion", conclusion)):
        if value:
            where.append(f"{column} = ?")
            args.append(value)
    if date_from:
        where.append("recorded_at >= ?")
        args.append(f"{date_from[:10]}T00:00")
    if date_to:
        where.append("recorded_at <= ?")
        args.append(f"{date_to[:10]}T23:59")
    term = re.sub(r"[%_]", "", query or "").strip()
    if term:
        where.append("(lot LIKE ? OR production_order LIKE ?)")
        args.extend([f"%{term}%"] * 2)
    clause = f" WHERE {' AND '.join(where)}" if where else ""
    limit = max(1, min(limit or CONFIG["list_limit"], CONFIG["max_limit"]))
    rows = db().all(f"SELECT {COLUMNS} FROM primary_records{clause} ORDER BY recorded_at DESC, created_at DESC LIMIT {limit}", args)
    totals = db().all(f"SELECT conclusion, COUNT(*) AS n FROM primary_records{clause} GROUP BY conclusion", args)
    return {"items": rows, "totals": {item["conclusion"]: item["n"] for item in totals}}


def dataset_rows() -> List[Dict[str, Any]]:
    rows = db().all(f"SELECT {COLUMNS} FROM primary_records ORDER BY recorded_at")
    defects: Dict[str, Dict[str, Any]] = {}
    for item in db().all("SELECT record_id, defect, units, pct FROM primary_defects"):
        defects.setdefault(item["record_id"], {}).update({f"defect_{item['defect']}_units": item["units"], f"defect_{item['defect']}_pct": item["pct"]})
    return [{**row, **defects.get(row["id"], {})} for row in rows]
