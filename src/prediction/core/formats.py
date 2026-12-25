from __future__ import annotations

import io
import os
import re
import sqlite3
import tempfile
import time
from typing import Callable, Dict, List, Tuple

import pandas as pd

from core import remote
from core.config import OPTIONS
from core.engine import ReadOptions, read_csv_detailed

CONFIG = OPTIONS["formats"]
FORMATS: Dict[str, dict] = {f["id"]: f for f in CONFIG["list"]}
BY_EXTENSION: Dict[str, str] = {ext: f["id"] for f in CONFIG["list"] for ext in f["extensions"]}
SQLITE_MAGIC = b"SQLite format 3\x00"
Part = Tuple[str, pd.DataFrame, dict]


class FormatError(ValueError):
    pass


def format_of(name: str) -> str | None:
    return BY_EXTENSION.get(os.path.splitext(name.lower())[1])


def is_readable(name: str) -> bool:
    fmt = format_of(name)
    return bool(fmt and FORMATS[fmt]["read"])


def _label(name: str, part: str | None, total: int) -> str:
    return f"{name} - {part}" if part and total > 1 else name


def _excel(raw: bytes, options: ReadOptions, fmt: str) -> List[Part]:
    engine = {"xlsx": "openpyxl", "xls": "xlrd", "ods": "odf"}[fmt]
    sheets = pd.read_excel(io.BytesIO(raw), sheet_name=None, engine=engine,
                           header=0 if options.header else None, skiprows=options.skip_rows)
    parts = [(n, d.dropna(how="all").dropna(axis=1, how="all")) for n, d in sheets.items()]
    parts = [(n, d) for n, d in parts if not d.empty][: CONFIG["max_sheets"]]
    if not options.header:
        parts = [(n, d.set_axis([f"col_{i + 1}" for i in range(d.shape[1])], axis=1)) for n, d in parts]
    return [(n, d, {"format": fmt, "part": n}) for n, d in parts]


def _tables(con: sqlite3.Connection) -> List[Part]:
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%'")]
    parts = []
    for table in names[: CONFIG["max_tables"]]:
        df = pd.read_sql_query(f'SELECT * FROM "{table.replace(chr(34), chr(34) * 2)}"', con)
        if not df.empty:
            parts.append((table, df, {"format": "sqlite", "part": table}))
    return parts


def _sqlite(raw: bytes) -> List[Part]:
    if not raw.startswith(SQLITE_MAGIC):
        raise FormatError("El archivo no es una base de datos SQLite válida.")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "db.sqlite")
        with open(path, "wb") as fh:
            fh.write(raw)
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            return _tables(con)
        finally:
            con.close()


ALLOWED_ACTIONS = {
    sqlite3.SQLITE_CREATE_TABLE, sqlite3.SQLITE_INSERT, sqlite3.SQLITE_CREATE_INDEX,
    sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_SAVEPOINT, sqlite3.SQLITE_CREATE_VIEW,
}


def _authorizer(action, arg1=None, *_):
    if action == sqlite3.SQLITE_UPDATE and arg1 in ("sqlite_master", "sqlite_temp_master"):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_OK if action in ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def run_script(script: str) -> sqlite3.Connection:
    if len(script) > CONFIG["sql_max_bytes"]:
        raise FormatError("El script SQL es demasiado grande.")
    con = sqlite3.connect(":memory:")
    deadline = time.monotonic() + CONFIG["sql_timeout"]
    con.set_authorizer(_authorizer)
    con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10000)
    try:
        con.executescript(script)
    except sqlite3.Error as exc:
        con.close()
        raise FormatError(
            f"No se pudo ejecutar el script SQL ({exc}). Solo se admiten scripts compatibles con SQLite "
            "con CREATE TABLE e INSERT."
        ) from exc
    return con


def _sql(raw: bytes) -> List[Part]:
    try:
        script = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        script = raw.decode("latin-1")
    con = run_script(script)
    try:
        parts = _tables(con)
    finally:
        con.close()
    return [(n, d, {**m, "format": "sql"}) for n, d, m in parts]


def _json(raw: bytes) -> List[Part]:
    return [("", remote.read_json(raw, ""), {"format": "json"})]


def _jsonl(raw: bytes) -> List[Part]:
    return [("", pd.read_json(io.BytesIO(raw), lines=True), {"format": "jsonl"})]


def _parquet(raw: bytes) -> List[Part]:
    return [("", pd.read_parquet(io.BytesIO(raw)), {"format": "parquet"})]


def _xml(raw: bytes) -> List[Part]:
    return [("", pd.read_xml(io.BytesIO(raw)), {"format": "xml"})]


def read_file(filename: str, raw: bytes, engine: str, options: ReadOptions) -> List[Tuple[str, pd.DataFrame, dict]]:
    fmt = format_of(filename) or "csv"
    if not FORMATS[fmt]["read"]:
        raise FormatError("Formato no admitido para lectura.")
    readers: Dict[str, Callable[[], List[Part]]] = {
        "xlsx": lambda: _excel(raw, options, "xlsx"),
        "xls": lambda: _excel(raw, options, "xls"),
        "ods": lambda: _excel(raw, options, "ods"),
        "sqlite": lambda: _sqlite(raw),
        "sql": lambda: _sql(raw),
        "json": lambda: _json(raw),
        "jsonl": lambda: _jsonl(raw),
        "parquet": lambda: _parquet(raw),
        "xml": lambda: _xml(raw),
    }
    if fmt in readers:
        try:
            parts = readers[fmt]()
        except FormatError:
            raise
        except Exception as exc:
            raise FormatError(f"No se pudo leer el archivo {fmt.upper()}: {exc}") from exc
    else:
        sep = "\t" if fmt == "tsv" and options.separator == "auto" else options.separator
        df, details = read_csv_detailed(raw, engine, ReadOptions(sep, options.encoding, options.decimal, options.header, options.skip_rows))
        parts = [("", df, {"format": fmt, **details})]
    parts = [p for p in parts if not p[1].empty]
    if not parts:
        raise FormatError("El archivo no contiene datos.")
    return [(_label(filename, part, len(parts)), df, {**details}) for part, df, details in parts]


def base_name(name: str) -> str:
    known = "|".join(ext.lstrip(".") for ext in BY_EXTENSION)
    return re.sub(rf"\.({known})\b", "", name, flags=re.I).strip() or "dataset"


def table_name(name: str) -> str:
    base = re.sub(r"\W+", "_", base_name(name)).strip("_").lower()
    return base if base and not base[0].isdigit() else f"t_{base}"


def _to_sqlite(df: pd.DataFrame, table: str) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    df.to_sql(table, con, index=False)
    return con


def write_file(df: pd.DataFrame, fmt: str, name: str) -> Tuple[bytes, str, str]:
    spec = FORMATS.get(fmt)
    if not spec or not spec["write"]:
        raise FormatError("Formato de exportación no admitido.")
    buf = io.BytesIO()
    if fmt in ("csv", "tsv"):
        df.to_csv(buf, index=False, sep="\t" if fmt == "tsv" else ",")
    elif fmt in ("xlsx", "ods"):
        if len(df) > 1_048_575:
            raise FormatError("El dataset supera el máximo de filas de una hoja de cálculo.")
        df.to_excel(buf, index=False, engine="openpyxl" if fmt == "xlsx" else "odf")
    elif fmt == "json":
        buf.write(df.to_json(orient="records", force_ascii=False, date_format="iso").encode("utf-8"))
    elif fmt == "jsonl":
        buf.write(df.to_json(orient="records", lines=True, force_ascii=False, date_format="iso").encode("utf-8"))
    elif fmt == "parquet":
        df.to_parquet(buf, index=False, engine="pyarrow")
    elif fmt == "xml":
        df.to_xml(buf, index=False)
    elif fmt == "sql":
        con = _to_sqlite(df, table_name(name))
        buf.write("\n".join(con.iterdump()).encode("utf-8"))
        con.close()
    elif fmt == "sqlite":
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "db.sqlite")
            con = sqlite3.connect(path)
            df.to_sql(table_name(name), con, index=False)
            con.close()
            buf.write(open(path, "rb").read())
    return buf.getvalue(), spec["mime"], spec["extensions"][0]
