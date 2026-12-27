"""
core/script_view.py — Conversión entre notebook (.ipynb) y texto editable en formato de celdas (# %%).
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from core.config import OPTIONS

CONFIG = OPTIONS["code"]["script"]
SPEC_PREFIX = CONFIG["spec_prefix"]
CODE_MARK = CONFIG["code_marker"]
TEXT_MARK = CONFIG["markdown_marker"]


def with_spec(text: str, spec: Dict[str, Any]) -> str:
    return f"{SPEC_PREFIX}{json.dumps(spec, ensure_ascii=False, separators=(',', ':'))}\n{text}"


def notebook_to_text(notebook: Dict[str, Any]) -> str:
    blocks: List[str] = []
    for cell in notebook["cells"]:
        source = "".join(cell["source"])
        if cell["cell_type"] == "markdown":
            body = "\n".join(f"# {line}" if line else "#" for line in source.splitlines())
            blocks.append(f"{TEXT_MARK}\n{body}")
        else:
            blocks.append(f"{CODE_MARK}\n{source}")
    return "\n\n".join(blocks) + "\n"


def text_to_notebook(text: str) -> Dict[str, Any]:
    cells: List[Dict[str, Any]] = []
    pending = [("code", [])] if not text.lstrip().startswith("# %%") else []
    for line in text.splitlines():
        if line.startswith(TEXT_MARK):
            pending.append(("markdown", []))
        elif line.startswith(CODE_MARK):
            pending.append(("code", []))
        else:
            if not pending:
                pending.append(("code", []))
            pending[-1][1].append(line)
    for kind, lines in pending:
        while lines and not lines[-1].strip():
            lines.pop()
        if not lines and kind == "code":
            continue
        if kind == "markdown":
            lines = [re.sub(r"^# ?", "", line) for line in lines]
        source = [f"{line}\n" for line in lines]
        if source:
            source[-1] = source[-1].rstrip("\n")
        cell: Dict[str, Any] = {"cell_type": kind, "metadata": {}, "source": source}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    return {
        "cells": cells,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
