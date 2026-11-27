from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse

router = APIRouter()


def _spa_index_path() -> Path | None:
    for d in (
        Path(__file__).parent / "static" / "spa",
        Path("/app/src/ai_wb/api/static/spa"),
    ):
        idx = d / "index.html"
        if idx.is_file():
            return idx
    return None


def spa_index():
    index = _spa_index_path()
    if index is not None:
        return FileResponse(index)
    return HTMLResponse(
        "<h1>UI не собран</h1><p>cd frontend && npm install && npm run build</p>",
        status_code=503,
    )


@router.get("/", response_model=None)
@router.get("/status", response_model=None)
@router.get("/anomalies", response_model=None)
@router.get("/anomalies/{anomaly_id}", response_model=None)
@router.get("/drafts", response_model=None)
@router.get("/settings", response_model=None)
@router.get("/campaigns", response_model=None)
@router.get("/incidents/{incident_id}", response_model=None)
def spa_routes():
    return spa_index()
