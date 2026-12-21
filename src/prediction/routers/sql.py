"""
routers/sql.py — Gestor SQL para TiDB, MySQL y MariaDB.
"""
from __future__ import annotations

import datetime as dt
import hmac
import os
import ssl
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator, List, Optional, Tuple
from urllib.parse import urlsplit

import pandas as pd
import pymysql
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from core.store import register

CONNECTIONS = {
    "tidb": {"label": "TiDB", "prefix": "DB", "port": 4000, "ssl": True},
    "mysql": {"label": "MySQL", "prefix": "MYSQL", "port": 3306, "ssl": False},
    "mariadb": {"label": "MariaDB", "prefix": "MARIADB", "port": 3306, "ssl": False},
}


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
LOCAL_KEY = "local"


def _is_local(request: Request) -> bool:
    if not request.client or request.client.host not in LOCAL_HOSTS:
        return False
    if "x-forwarded-for" in request.headers:
        return False
    urls = [f"//{request.headers.get('host', '')}", request.headers.get("origin")]
    return all(urlsplit(url).hostname in LOCAL_HOSTS for url in urls if url)


def _check_key(request: Request, x_sql_key: str = Header(default="")) -> None:
    expected = os.getenv("SQL_ACCESS_KEY") or (LOCAL_KEY if _is_local(request) else "")
    if not expected:
        raise HTTPException(503, "Define SQL_ACCESS_KEY en el servidor para habilitar el gestor SQL.")
    if not hmac.compare_digest(x_sql_key.encode(), expected.encode()):
        raise HTTPException(401, "Clave de acceso SQL incorrecta.")


router = APIRouter(prefix="/sql", dependencies=[Depends(_check_key)])


class Query(BaseModel):
    query: str = Field(min_length=1)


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


@router.get("/{conn_id}/tables")
def tables(conn_id: str):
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
    return {"tables": [{"name": name, "columns": columns} for name, columns in result.items()]}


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
