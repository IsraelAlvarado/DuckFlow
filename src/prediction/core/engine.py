from __future__ import annotations

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple, Union

import pandas as pd

from core.config import OPTIONS

LOAD = OPTIONS["load"]
SUPPORTED_ENGINES: Tuple[str, ...] = tuple(e["id"] for e in LOAD["engines"])
DEFAULT_ENGINE = SUPPORTED_ENGINES[0]
SEPARATORS: List[str] = [s["id"] for s in LOAD["separators"] if s["id"] != "auto"]
ENCODINGS: List[str] = [e["id"] for e in LOAD["encodings"] if e["id"] != "auto"]
DECIMALS: List[str] = [d["id"] for d in LOAD["decimals"] if d["id"] != "auto"]
EXTENSIONS: Tuple[str, ...] = tuple(LOAD["extensions"])
AUTO = "auto"
TRUE_VALUES = ("true", "1", "on", "si", "yes")
COMMA_NUMBER = re.compile(r"^-?\d+,\d+$")
DOT_NUMBER = re.compile(r"^-?\d+\.\d+$")


@dataclass(frozen=True)
class ReadOptions:
    separator: str = AUTO
    encoding: str = AUTO
    decimal: str = AUTO
    header: bool = True
    skip_rows: Optional[int] = None


DEFAULT_OPTIONS = ReadOptions(**LOAD["defaults"])


def _validate(engine: str) -> str:
    e = engine.lower().strip()
    if e not in SUPPORTED_ENGINES:
        raise ValueError(
            f"Engine '{engine}' no soportado. Usa: {', '.join(SUPPORTED_ENGINES)}"
        )
    return e


def parse_options(
    separator: str = AUTO,
    encoding: str = AUTO,
    header: Union[str, bool] = True,
    skip_rows: Union[str, int, None] = None,
    decimal: str = AUTO,
) -> ReadOptions:
    if separator not in (AUTO, *SEPARATORS):
        raise ValueError("Separador no soportado.")
    if encoding not in (AUTO, *ENCODINGS):
        raise ValueError("Codificación no soportada.")
    if decimal not in (AUTO, *DECIMALS):
        raise ValueError("Separador decimal no soportado.")
    skip = None if skip_rows is None or str(skip_rows).strip() == "" else int(skip_rows)
    if skip is not None and skip < 0:
        raise ValueError("Las filas a omitir no pueden ser negativas.")
    return ReadOptions(separator, encoding, decimal, str(header).lower() in TRUE_VALUES, skip)


def is_supported_file(name: str) -> bool:
    return name.lower().endswith(EXTENSIONS)


def _decode(raw: bytes, encoding: str) -> Tuple[str, str]:
    for candidate in ENCODINGS if encoding == AUTO else [encoding]:
        try:
            return raw.decode(candidate), candidate
        except UnicodeDecodeError:
            continue
    raise ValueError(f"No se pudo decodificar el archivo con la codificación '{encoding}'.")


def _field_count(line: str, separator: str) -> int:
    return len(next(csv.reader([line], delimiter=separator), []))


def _modal(counts: List[int]) -> Tuple[int, int]:
    value, freq = max(Counter(counts).items(), key=lambda item: (item[1], item[0]))
    return value, freq


def _detect_separator(lines: List[str]) -> str:
    best, best_score = SEPARATORS[0], (0, 0)
    for separator in SEPARATORS:
        fields, freq = _modal([_field_count(line, separator) for line in lines])
        score = (freq if fields > 1 else 0, fields)
        if score > best_score:
            best, best_score = separator, score
    return best


def _detect_skip(lines: List[str], separator: str) -> int:
    counts = [_field_count(line, separator) if line.strip() else None for line in lines]
    present = [c for c in counts if c is not None]
    if not present:
        return 0
    modal, _ = _modal(present)
    if modal <= 1:
        return 0
    skip = 0
    for count in counts:
        if count is not None and count != 1:
            break
        skip += 1
    return skip


def _detect_decimal(lines: List[str], separator: str) -> str:
    cells = [c.strip() for line in lines for c in next(csv.reader([line], delimiter=separator), [])]
    commas = sum(bool(COMMA_NUMBER.match(c)) for c in cells)
    dots = sum(bool(DOT_NUMBER.match(c)) for c in cells)
    return "," if separator != "," and commas and not dots else "."


def _parse_pandas(text: str, separator: str, skip: int, header: bool, decimal: str) -> pd.DataFrame:
    return pd.read_csv(
        io.StringIO(text), sep=separator, skiprows=skip, header=0 if header else None, decimal=decimal
    )


def _parse_polars(text: str, separator: str, skip: int, header: bool, decimal: str) -> pd.DataFrame:
    try:
        import polars as pl
    except ImportError as exc:
        raise ImportError("Polars no instalado. Ejecuta: pip install polars") from exc
    return pl.read_csv(
        text.encode("utf-8"),
        separator=separator,
        skip_rows=skip,
        has_header=header,
        decimal_comma=decimal == ",",
        infer_schema_length=10_000,
        ignore_errors=True,
    ).to_pandas()


_PARSERS = {"pandas": _parse_pandas, "polars": _parse_polars}


def read_csv_detailed(
    source: Union[str, bytes, io.BytesIO],
    engine: str = DEFAULT_ENGINE,
    options: Optional[ReadOptions] = None,
) -> Tuple[pd.DataFrame, dict]:
    engine = _validate(engine)
    options = options or DEFAULT_OPTIONS

    if isinstance(source, io.BytesIO):
        raw = source.getvalue()
    elif isinstance(source, str):
        raw = Path(source).read_bytes()
    else:
        raw = source

    text, encoding = _decode(raw, options.encoding)
    lines = text.splitlines()
    window = LOAD["sniff_lines"]
    start = options.skip_rows or 0

    separator = options.separator
    if separator == AUTO:
        separator = _detect_separator([l for l in lines[start:start + window] if l.strip()])

    skip = options.skip_rows
    if skip is None:
        skip = _detect_skip(lines[:window], separator)

    decimal = options.decimal
    if decimal == AUTO:
        decimal = _detect_decimal([l for l in lines[skip:skip + window] if l.strip()], separator)

    try:
        df = _PARSERS[engine](text, separator, skip, options.header, decimal)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        raise ValueError(
            f"No se pudo leer el archivo ({exc}). Prueba otro separador o ajusta las filas a omitir."
        ) from exc

    if not options.header:
        df.columns = [f"col_{i}" for i in range(1, len(df.columns) + 1)]

    details = {
        "separator": separator,
        "encoding": encoding,
        "decimal": decimal,
        "skip_rows": skip,
        "header": options.header,
    }
    return df, details


def read_csv(
    source: Union[str, bytes, io.BytesIO],
    engine: str = DEFAULT_ENGINE,
    options: Optional[ReadOptions] = None,
) -> pd.DataFrame:
    return read_csv_detailed(source, engine, options)[0]


def engine_label(engine: str) -> str:
    labels = {e["id"]: e["label"] for e in LOAD["engines"]}
    return labels.get(engine.lower(), engine)
