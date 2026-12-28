"""
core/database.py — Acceso unificado a SQLite (local) o TiDB/MySQL (persistente).

El backend se elige con la variable APP_DB (sqlite | tidb | mysql); sin ella
se usa persistence.backend de options.yaml. Las credenciales de TiDB se leen
de las variables DB_HOST, DB_PORT, DB_USERNAME, DB_PASSWORD y DB_DATABASE
(la base puede cambiarse con APP_DB_DATABASE).
"""
from __future__ import annotations

import datetime as dt
import os
import re
import sqlite3
import ssl
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from core.config import OPTIONS

CONFIG = OPTIONS["persistence"]
_MYSQL = CONFIG["mysql"]
_OR_IGNORE = re.compile(r"\bINSERT\s+OR\s+IGNORE\b", re.IGNORECASE)
_OR_REPLACE = re.compile(r"\bINSERT\s+OR\s+REPLACE\b", re.IGNORECASE)

_lock = threading.RLock()
_mysql_conn: Any = None
_mysql_ready = False


def backend() -> str:
    return os.getenv(CONFIG["backend_env"], CONFIG["backend"]).strip().lower()


def uses_mysql() -> bool:
    return backend() in ("tidb", "mysql")


def _setting(key: str, default: str = "") -> str:
    return os.getenv(f"{_MYSQL['env_prefix']}_{key}", default)


def _target_database() -> Optional[str]:
    name = os.getenv(_MYSQL["database_env"], "").strip()
    if not name:
        return _setting("DATABASE") or None
    if not re.fullmatch(_MYSQL["database_pattern"], name):
        raise RuntimeError(CONFIG["messages"]["bad_database"].format(env=_MYSQL["database_env"]))
    return name


def _open(database: Optional[str]) -> Any:
    import pymysql

    use_ssl = os.getenv(_MYSQL["ssl_env"], str(_MYSQL["ssl"])).lower() == "true"
    timeout = int(_MYSQL["timeout"])
    return pymysql.connect(
        host=_setting("HOST"),
        port=int(_setting("PORT", str(_MYSQL["port"]))),
        user=_setting("USERNAME"),
        password=_setting("PASSWORD"),
        database=database,
        ssl=ssl.create_default_context() if use_ssl else None,
        connect_timeout=timeout,
        read_timeout=timeout,
        write_timeout=timeout,
        charset=_MYSQL["charset"],
        autocommit=True,
    )


def _mysql_connect() -> Any:
    import pymysql

    if not _setting("HOST"):
        raise RuntimeError(CONFIG["messages"]["not_configured"])
    database = _target_database()
    try:
        return _open(database)
    except pymysql.err.OperationalError as exc:
        if not (database and exc.args[0] == _MYSQL["unknown_database_code"] and _MYSQL["create_database"]):
            raise
    admin = _open(None)
    try:
        with admin.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{database}` CHARACTER SET {_MYSQL['charset']}")
    except pymysql.err.MySQLError as exc:
        raise RuntimeError(CONFIG["messages"]["cannot_create_database"].format(name=database, error=exc.args[-1])) from exc
    finally:
        admin.close()
    return _open(database)


def _create_schema(con: Any) -> None:
    script = (Path(__file__).with_name(_MYSQL["schema_file"])).read_text(encoding="utf-8")
    with con.cursor() as cur:
        for statement in filter(None, (part.strip() for part in script.split(";"))):
            cur.execute(statement)


def _plain(value: Any) -> Any:
    return str(value) if isinstance(value, (dt.datetime, dt.date)) else value


class Database:
    """Interfaz común: execute, all y one con parámetros `?` en ambos motores."""

    def __init__(self, sqlite_path: Callable[[], Path], sqlite_setup: Callable[[sqlite3.Connection], None]):
        self._sqlite_path = sqlite_path
        self._sqlite_setup = sqlite_setup
        self._sqlite: Optional[sqlite3.Connection] = None

    @property
    def mysql(self) -> bool:
        return uses_mysql()

    @property
    def row_tiebreak(self) -> str:
        return "id" if self.mysql else "rowid"

    def _sqlite_con(self) -> sqlite3.Connection:
        if self._sqlite is None:
            path = self._sqlite_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            self._sqlite_setup(con)
            self._sqlite = con
        return self._sqlite

    def _mysql_con(self) -> Any:
        global _mysql_conn, _mysql_ready
        if _mysql_conn is None or not _mysql_conn.open:
            _mysql_conn = _mysql_connect()
            _mysql_ready = False
        if not _mysql_ready:
            _create_schema(_mysql_conn)
            _mysql_ready = True
        return _mysql_conn

    def _run(self, sql: str, args: Sequence[Any]) -> tuple:
        if not self.mysql:
            with _lock:
                cur = self._sqlite_con().execute(sql, list(args))
                names = [c[0] for c in cur.description] if cur.description else []
                return names, cur.fetchall() if names else [], cur.rowcount
        import pymysql

        global _mysql_conn
        statement = _OR_REPLACE.sub("REPLACE", _OR_IGNORE.sub("INSERT IGNORE", sql)).replace("%", "%%").replace("?", "%s")
        with _lock:
            for attempt in (1, 2):
                try:
                    with self._mysql_con().cursor() as cur:
                        cur.execute(statement, list(args))
                        names = [c[0] for c in cur.description] if cur.description else []
                        return names, list(cur.fetchall()) if names else [], cur.rowcount
                except (pymysql.err.OperationalError, pymysql.err.InterfaceError):
                    if attempt == 2:
                        raise
                    try:
                        _mysql_conn.close()
                    except Exception:
                        pass
                    _mysql_conn = None
        raise RuntimeError("unreachable")

    def ensure_columns(self, table: str, columns: Dict[str, str]) -> None:
        if self.mysql:
            existing = {row[0] for row in self.rows(f"SHOW COLUMNS FROM {table}")}
        else:
            existing = {row[1] for row in self.rows(f"PRAGMA table_info({table})")}
        for name, definition in columns.items():
            if name not in existing:
                self.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

    def execute(self, sql: str, args: Sequence[Any] = ()) -> int:
        return self._run(sql, args)[2]

    def rows(self, sql: str, args: Sequence[Any] = ()) -> List[tuple]:
        return [tuple(row) for row in self._run(sql, args)[1]]

    def all(self, sql: str, args: Sequence[Any] = ()) -> List[Dict[str, Any]]:
        names, rows, _ = self._run(sql, args)
        return [{n: _plain(v) for n, v in zip(names, row)} for row in rows]

    def one(self, sql: str, args: Sequence[Any] = ()) -> Optional[Dict[str, Any]]:
        rows = self.all(sql, args)
        return rows[0] if rows else None
