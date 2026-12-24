from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

_COUNTRIES = json.loads((Path(__file__).parent / "countries.json").read_text(encoding="utf-8"))
_LABELS: Dict[str, str] = {c["iso3"]: c["label"] for c in _COUNTRIES}
_INDEX: Dict[str, str] = {}
for _c in _COUNTRIES:
    _INDEX[_c["iso3"].lower()] = _c["iso3"]
    _INDEX.setdefault(_c["iso2"].lower(), _c["iso3"])
for _c in _COUNTRIES:
    for _name in _c["names"]:
        _INDEX.setdefault(_name, _c["iso3"])


def normalize(text: str) -> str:
    stripped = "".join(ch for ch in unicodedata.normalize("NFD", str(text).lower()) if unicodedata.category(ch) != "Mn")
    return " ".join(stripped.split())


def label(iso3: str) -> str:
    return _LABELS.get(iso3, iso3)


def resolve(series: pd.Series) -> Tuple[pd.Series, List[str]]:
    keys = series.dropna().astype(str).unique()
    mapping = {k: _INDEX.get(normalize(k)) for k in keys}
    unmatched = sorted(k for k, v in mapping.items() if v is None)
    return series.astype(str).map(mapping), unmatched
