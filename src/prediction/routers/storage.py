"""
routers/storage.py — Estado del almacenamiento (base de datos y archivos).

  GET /api/v1/storage/status
"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from core import database, files

router = APIRouter(prefix="/storage")


@router.get("/status")
async def status():
    return {"database": database.backend(), "files": await run_in_threadpool(files.status)}
