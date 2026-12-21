from __future__ import annotations

import os
from pathlib import Path

import yaml


def load_config(name: str, env: str) -> dict:
    path = Path(os.getenv(env) or Path(__file__).parent / name)
    return yaml.safe_load(path.read_text(encoding="utf-8"))


OPTIONS = load_config("options.yaml", "OPTIONS_CONFIG")
