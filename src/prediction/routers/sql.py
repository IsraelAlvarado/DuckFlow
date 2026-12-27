"""
routers/sql.py — Gestor SQL para TiDB, MySQL y MariaDB.
"""
from __future__ import annotations

import datetime as dt
import os
import ssl
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator, List, Optional, Tuple

import pandas as pd
import pymysql
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from core import ai
from core.access import key_checker
from core.config import OPTIONS
from core.store import register, require_dataset

CONNECTIONS = {
    "tidb": {"label": "TiDB", "prefix": "DB", "port": 4000, "ssl": True},
    "mysql": {"label": "MySQL", "prefix": "MYSQL", "port": 3306, "ssl": False},
    "mariadb": {"label": "MariaDB", "prefix": "MARIADB", "port": 3306, "ssl": False},
}


_check_key = key_checker("SQL_ACCESS_KEY", "X-SQL-Key", "el gestor SQL")


router = APIRouter(prefix="/sql", dependencies=[Depends(_check_key)])


class Query(BaseModel):
    query: str = Field(min_length=1)


class Assist(BaseModel):
    question: str = Field(min_length=1)
    query: str = ""
    error: str = ""
    model: Optional[str] = None


class Import(Query):
    name: str = Field(min_length=1, max_length=120)


def _setting(conn_id: str, key: str, default: str = "") -> str:
    return os.getenv(f"{CONNECTIONS[conn_id]['prefix']}_{key}", default)


@contextmanager
def _connect(conn_id: str) -> Iterator[pymysql.connections.Connection]:
    config = CONNECTIONS.get(conn_id)
    if not config:
        raise HTTPException(404, "Conexión no soportada.")
    if not _setting(conn_id, "HOST"):
        raise HTTPException(503, f"{config['label']} no está configurado.")

    use_ssl = _setting(conn_id, "SSL", str(config["ssl"])).lower() == "true"
    timeout = int(os.getenv("SQL_TIMEOUT", "30"))
    connection = None
    try:
        connection = pymysql.connect(
            host=_setting(conn_id, "HOST"),
            port=int(_setting(conn_id, "PORT", str(config["port"]))),
            user=_setting(conn_id, "USERNAME"),
            password=_setting(conn_id, "PASSWORD"),
            database=_setting(conn_id, "DATABASE") or None,
            ssl=ssl.create_default_context() if use_ssl else None,
            connect_timeout=timeout,
            read_timeout=timeout,
            write_timeout=timeout,
            charset="utf8mb4",
            autocommit=True,
        )
        yield connection
    except pymysql.MySQLError as exc:
        raise HTTPException(400, str(exc.args[-1])) from exc
    finally:
        if connection and connection.open:
            connection.close()


def _run(conn_id: str, query: str, limit: int) -> Tuple[List[str], List[tuple], bool, int]:
    with _connect(conn_id) as connection:
        cursor = connection.cursor(pymysql.cursors.SSCursor)
        affected = cursor.execute(query)
        if cursor.description is None:
            return [], [], False, affected
        columns = _unique([column[0] for column in cursor.description])
        rows = cursor.fetchmany(limit + 1)
        return columns, list(rows[:limit]), len(rows) > limit, 0


def _unique(names: List[str]) -> List[str]:
    result: List[str] = []
    for name in names:
        candidate, index = name, 2
        while candidate in result:
            candidate, index = f"{name}_{index}", index + 1
        result.append(candidate)
    return result


def _plain(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, (dt.date, dt.timedelta)):
        return str(value)
    if isinstance(value, Decimal) or (isinstance(value, int) and abs(value) > 2**53):
        return str(value)
    return value


def _series(values: pd.Series) -> pd.Series:
    sample = values.dropna()
    if sample.empty:
        return values
    first = sample.iloc[0]
    if isinstance(first, Decimal):
        return pd.to_numeric(values)
    if isinstance(first, dt.date):
        return pd.to_datetime(values, errors="coerce")
    if isinstance(first, (bytes, dt.timedelta)):
        return values.map(_plain, na_action="ignore")
    return values


@router.get("/connections")
def connections():
    return {
        "connections": [
            {
                "id": conn_id,
                "label": config["label"],
                "active": bool(_setting(conn_id, "HOST")),
                "database": _setting(conn_id, "DATABASE"),
            }
            for conn_id, config in CONNECTIONS.items()
        ]
    }


def _schema(conn_id: str) -> List[dict]:
    with _connect(conn_id) as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, column_type
            FROM information_schema.columns
            WHERE table_schema = DATABASE()
            ORDER BY table_name, ordinal_position
            """
        )
        result: dict = {}
        for table, column, column_type in cursor.fetchall():
            result.setdefault(table, []).append({"name": column, "type": column_type})
    return [{"name": name, "columns": columns} for name, columns in result.items()]


@router.get("/{conn_id}/tables")
def tables(conn_id: str):
    return {"tables": _schema(conn_id)}


@router.post("/{conn_id}/query")
def query(conn_id: str, body: Query):
    columns, rows, truncated, affected = _run(
        conn_id, body.query, int(os.getenv("SQL_MAX_ROWS", "500"))
    )
    return {
        "columns": columns,
        "rows": [[_plain(value) for value in row] for row in rows],
        "truncated": truncated,
        "affected": affected,
    }


def _assist_context(conn_id: str, body: Assist) -> str:
    config = OPTIONS["ai"]["sql"]
    lines = [f"Motor: {CONNECTIONS[conn_id]['label']}", "Tablas:"]
    for table in _schema(conn_id)[: config["max_tables"]]:
        columns = ", ".join(f"{c['name']} {c['type']}" for c in table["columns"][: config["max_columns"]])
        lines.append(f"- {table['name']}({columns})")
    if body.query.strip():
        lines.append(f"Consulta actual:\n{body.query.strip()[: config['max_query_chars']]}")
    if body.error.strip():
        lines.append(f"Error al ejecutarla: {body.error.strip()[: config['max_error_chars']]}")
    lines.append(f"Petición: {body.question.strip()[: OPTIONS['ai']['max_question_chars']]}")
    return "\n".join(lines)


@router.post("/{conn_id}/assist")
async def assist(conn_id: str, body: Assist):
    context = await run_in_threadpool(_assist_context, conn_id, body)
    try:
        raw = await run_in_threadpool(ai.ask_json, OPTIONS["ai"]["sql"]["system_prompt"], context, body.model)
    except ai.AIError as exc:
        raise HTTPException(exc.code if exc.code == 400 else 502, str(exc))
    query_text = str(raw.get("query", "")).strip()
    if query_text.startswith("```"):
        query_text = query_text.strip("`").removeprefix("sql").strip()
    return {"answer": str(raw.get("answer", ""))[:1000], "query": query_text}


@router.post("/{conn_id}/import")
def import_query(conn_id: str, body: Import):
    limit = int(os.getenv("SQL_IMPORT_MAX_ROWS", "200000"))
    columns, rows, truncated, _ = _run(conn_id, body.query, limit)
    if not rows:
        raise HTTPException(400, "La consulta no devolvió filas.")
    if truncated:
        raise HTTPException(400, f"La consulta supera el máximo de {limit} filas.")
    df = pd.DataFrame(rows, columns=columns)
    for column in df.columns:
        df[column] = _series(df[column])
    name = body.name if body.name.lower().endswith(".csv") else f"{body.name}.csv"
    return register(df, name)


LIVE = OPTIONS["dashboard"]["live"]


class Live(BaseModel):
    table: str = Field(min_length=1, max_length=128)


def _live_frame(conn_id: str, table: str) -> Tuple[pd.DataFrame, bool]:
    if table not in {item["name"] for item in _schema(conn_id)}:
        raise HTTPException(404, f"La tabla '{table}' no existe en {conn_id}.")
    escaped = table.replace("`", "``")
    columns, rows, truncated, _ = _run(conn_id, f"SELECT * FROM `{escaped}`", LIVE["max_rows"])
    df = pd.DataFrame(rows, columns=columns)
    for column in df.columns:
        df[column] = _series(df[column])
    return df, truncated


def _live_info(dataset_id: str, conn_id: str, table: str, df: pd.DataFrame, truncated: bool) -> dict:
    info = register(df, f"{conn_id}.{table}", dataset_id)
    return {**info, "live": {"connection": conn_id, "table": table, "truncated": truncated, "max_rows": LIVE["max_rows"], "refreshed_at": dt.datetime.now().isoformat(timespec="seconds")}}


@router.post("/{conn_id}/live")
def live_connect(conn_id: str, body: Live):
    df, truncated = _live_frame(conn_id, body.table)
    return _live_info(f"{LIVE['id_prefix']}{conn_id}-{body.table}", conn_id, body.table, df, truncated)


@router.post("/live/{dataset_id}/refresh")
def live_refresh(dataset_id: str):
    prefix = LIVE["id_prefix"]
    if not dataset_id.startswith(prefix):
        raise HTTPException(400, "El dataset no proviene de una tabla en vivo.")
    require_dataset(dataset_id)
    conn_id, _, table = dataset_id[len(prefix):].partition("-")
    df, truncated = _live_frame(conn_id, table)
    return _live_info(dataset_id, conn_id, table, df, truncated)
