"""
core/reception.py — Recepción de materia prima: capa de datos y validaciones.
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

CONFIG = OPTIONS["reception"]
MSG = CONFIG["messages"]
DATE_FORMAT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
COLUMNS = (
    "id, lot, material, origin_type, origin_name, station, pond, weight, unit, weight_kg, containers, "
    "container_type, received_at, cert_asc, cert_bap, sulfite, contamination_free, notes, created_by, created_at, updated_at"
)
FLAGS: Dict[str, List[str]] = OPTIONS["flags"]
_database: Optional[Database] = None


def _sqlite_setup(con: sqlite3.Connection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS receptions (
            id TEXT PRIMARY KEY, lot TEXT NOT NULL UNIQUE, material TEXT NOT NULL, origin_type TEXT NOT NULL,
            origin_name TEXT NOT NULL DEFAULT '', station TEXT NOT NULL DEFAULT '', pond TEXT NOT NULL DEFAULT '',
            weight REAL NOT NULL, unit TEXT NOT NULL, weight_kg REAL NOT NULL, containers INTEGER NOT NULL,
            container_type TEXT NOT NULL, received_at TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
            created_by TEXT NOT NULL DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    con.execute("CREATE INDEX IF NOT EXISTS receptions_received ON receptions (received_at)")


def db() -> Database:
    global _database
    if _database is None:
        default = Path(os.getenv("DB_PATH", "data/catalog.sqlite")).with_name("reception.sqlite")
        _database = Database(lambda: Path(os.getenv("RECEPTION_DB_PATH", str(default))), _sqlite_setup)
        _database.ensure_columns("receptions", {key: "VARCHAR(20) NOT NULL DEFAULT ''" for key in FLAGS})
    return _database


def public_config() -> Dict[str, Any]:
    return {key: CONFIG[key] for key in (
        "materials", "origin_types", "units", "default_unit", "container_types", "default_container",
        "max_weight", "max_containers", "list_limit", "label", "delete_roles",
    )} | {"flags": FLAGS}


def now_local() -> str:
    return datetime.now(ZoneInfo(CONFIG["timezone"])).strftime("%Y-%m-%dT%H:%M")


def suggest_lot(received_at: str = "") -> str:
    moment = received_at if DATE_FORMAT.match(received_at or "") else now_local()
    day = moment[:10]
    count = db().one("SELECT COUNT(*) AS n FROM receptions WHERE received_at LIKE ?", [f"{day}%"])["n"]
    year, month, date = day.split("-")
    while True:
        count += 1
        lot = CONFIG["lot_pattern"].format(
            yy=year[2:], yyyy=year, mm=month, dd=date, seq=str(count).zfill(CONFIG["seq_digits"])
        )
        if not db().one("SELECT 1 AS x FROM receptions WHERE lot = ?", [lot]):
            return lot


def _clean(body: Dict[str, Any]) -> Dict[str, Any]:
    text = lambda key: str(body.get(key) or "").strip()
    data: Dict[str, Any] = {
        "material": text("material"), "origin_type": text("origin_type"), "origin_name": text("origin_name"),
        "station": text("station"), "pond": text("pond"), "unit": text("unit") or CONFIG["default_unit"],
        "container_type": text("container_type") or CONFIG["default_container"],
        "received_at": text("received_at") or now_local(), "notes": text("notes")[:500], "lot": text("lot"),
    }
    for key, options in FLAGS.items():
        data[key] = text(key)
        if data[key] and data[key] not in options:
            raise HTTPException(400, MSG["bad_option"].format(field=key))
    if not data["material"]:
        raise HTTPException(400, MSG["bad_material"])
    if data["origin_type"] not in CONFIG["origin_types"]:
        raise HTTPException(400, MSG["bad_origin"])
    if data["origin_type"] == "third_party" and not data["origin_name"]:
        raise HTTPException(400, MSG["need_origin"])
    if not (data["station"] or data["pond"]):
        raise HTTPException(400, MSG["need_source"])
    if data["unit"] not in CONFIG["units"]:
        raise HTTPException(400, MSG["bad_unit"])
    if data["container_type"] not in CONFIG["container_types"]:
        raise HTTPException(400, MSG["bad_container_type"])
    if not DATE_FORMAT.match(data["received_at"]):
        raise HTTPException(400, MSG["bad_date"])
    try:
        weight = float(body.get("weight"))
        containers = int(body.get("containers"))
    except (TypeError, ValueError):
        raise HTTPException(400, MSG["bad_weight"])
    if not 0 < weight <= CONFIG["max_weight"]:
        raise HTTPException(400, MSG["bad_weight"])
    if not 1 <= containers <= CONFIG["max_containers"]:
        raise HTTPException(400, MSG["bad_containers"].format(max=CONFIG["max_containers"]))
    data.update(
        weight=round(weight, 3), containers=containers,
        weight_kg=round(weight * (CONFIG["kg_per_lb"] if data["unit"] == "lb" else 1), 3),
    )
    return data


def _check_lot(lot: str, own_id: str = "") -> None:
    other = db().one("SELECT id FROM receptions WHERE lot = ?", [lot])
    if other and other["id"] != own_id:
        raise HTTPException(409, MSG["lot_exists"].format(lot=lot))


def get(reception_id: str) -> Dict[str, Any]:
    row = db().one(f"SELECT {COLUMNS} FROM receptions WHERE id = ?", [reception_id])
    if not row:
        raise HTTPException(404, MSG["not_found"])
    return row


def create(user: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
    data = _clean(body)
    data["lot"] = data["lot"] or suggest_lot(data["received_at"])
    _check_lot(data["lot"])
    reception_id = uuid.uuid4().hex[:12]
    db().execute(
        "INSERT INTO receptions (id, lot, material, origin_type, origin_name, station, pond, weight, unit, weight_kg, "
        "containers, container_type, received_at, cert_asc, cert_bap, sulfite, contamination_free, notes, created_by) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [reception_id, data["lot"], data["material"], data["origin_type"], data["origin_name"], data["station"],
         data["pond"], data["weight"], data["unit"], data["weight_kg"], data["containers"], data["container_type"],
         data["received_at"], data["cert_asc"], data["cert_bap"], data["sulfite"], data["contamination_free"],
         data["notes"], user["username"]],
    )
    return get(reception_id)


def update(reception_id: str, body: Dict[str, Any]) -> Dict[str, Any]:
    current = get(reception_id)
    data = _clean({**current, **body})
    data["lot"] = data["lot"] or current["lot"]
    _check_lot(data["lot"], reception_id)
    db().execute(
        "UPDATE receptions SET lot = ?, material = ?, origin_type = ?, origin_name = ?, station = ?, pond = ?, weight = ?, "
        "unit = ?, weight_kg = ?, containers = ?, container_type = ?, received_at = ?, cert_asc = ?, cert_bap = ?, "
        "sulfite = ?, contamination_free = ?, notes = ?, "
        "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        [data["lot"], data["material"], data["origin_type"], data["origin_name"], data["station"], data["pond"],
         data["weight"], data["unit"], data["weight_kg"], data["containers"], data["container_type"],
         data["received_at"], data["cert_asc"], data["cert_bap"], data["sulfite"], data["contamination_free"],
         data["notes"], reception_id],
    )
    return get(reception_id)


def delete(reception_id: str) -> None:
    get(reception_id)
    db().execute("DELETE FROM receptions WHERE id = ?", [reception_id])


def listing(date_from: str, date_to: str, query: str, origin_type: str, limit: int) -> Dict[str, Any]:
    where: List[str] = []
    args: List[Any] = []
    if date_from:
        where.append("received_at >= ?")
        args.append(f"{date_from[:10]}T00:00")
    if date_to:
        where.append("received_at <= ?")
        args.append(f"{date_to[:10]}T23:59")
    if origin_type:
        where.append("origin_type = ?")
        args.append(origin_type)
    term = re.sub(r"[%_]", "", query or "").strip()
    if term:
        fields = ("lot", "material", "origin_name", "station", "pond")
        where.append("(" + " OR ".join(f"{field} LIKE ?" for field in fields) + ")")
        args.extend([f"%{term}%"] * len(fields))
    clause = f" WHERE {' AND '.join(where)}" if where else ""
    limit = max(1, min(limit or CONFIG["list_limit"], CONFIG["max_limit"]))
    totals = db().one(
        f"SELECT COUNT(*) AS n, COALESCE(SUM(weight_kg), 0) AS kg, COALESCE(SUM(containers), 0) AS containers "
        f"FROM receptions{clause}", args)
    rows = db().all(
        f"SELECT {COLUMNS} FROM receptions{clause} ORDER BY received_at DESC, created_at DESC LIMIT {limit}", args)
    return {
        "items": rows,
        "totals": {"count": totals["n"], "weight_kg": round(float(totals["kg"]), 3), "containers": int(totals["containers"])},
    }
