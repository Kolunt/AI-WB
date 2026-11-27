from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from ai_wb.api.routes_cases import router as cases_router
from ai_wb.api.routes_max import router as max_router
from ai_wb.api.routes_max_settings import router as max_settings_router
from ai_wb.api.routes_settings import router as settings_router
from ai_wb.api.routes_ui import router as ui_router
from ai_wb.api.spa import router as spa_router
from ai_wb.api.status_snapshot import build_status, health_subset
from ai_wb.flow import enqueue_event
from ai_wb.cases.messages import insert_case_message
from ai_wb.store.db import get_db, utc_now_iso
from ai_wb.wb.execute import WriteBlockedError, execute_create_draft, execute_daily_limit, execute_pause

def _resolve_spa_dir() -> Path | None:
    candidates = [
        Path(__file__).parent / "static" / "spa",
        Path("/app/src/ai_wb/api/static/spa"),
    ]
    for d in candidates:
        if (d / "app.js").is_file():
            return d
    return None


SPA_DIR = _resolve_spa_dir()

app = FastAPI(title="AI-WB")


class _SpaNoCacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response


app.add_middleware(_SpaNoCacheMiddleware)

if SPA_DIR is not None:
    app.mount("/assets", StaticFiles(directory=SPA_DIR), name="spa-assets")

app.include_router(settings_router)
app.include_router(max_settings_router)
app.include_router(max_router)
app.include_router(ui_router)
app.include_router(cases_router)
app.include_router(spa_router)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/health")
def health() -> JSONResponse:
    return JSONResponse(health_subset())


@app.get("/api/status")
def api_status() -> JSONResponse:
    return JSONResponse(build_status())


@app.post("/incidents/{incident_id}/dismiss")
def dismiss_incident(incident_id: int):
    db = get_db()
    with db.session() as conn:
        conn.execute(
            "UPDATE incidents SET status = 'dismissed', updated_at = ? WHERE id = ?",
            (utc_now_iso(), incident_id),
        )
        try:
            insert_case_message(conn, "incident", incident_id, "system", "Инцидент закрыт в UI.")
        except ValueError:
            pass
    return JSONResponse({"ok": True})


@app.post("/incidents/{incident_id}/pause")
def pause_incident(incident_id: int):
    db = get_db()
    with db.session() as conn:
        row = conn.execute("SELECT advert_id FROM incidents WHERE id = ?", (incident_id,)).fetchone()
    if not row:
        raise HTTPException(404)
    try:
        result = execute_pause(int(row["advert_id"]), incident_id)
        with db.session() as conn:
            try:
                insert_case_message(
                    conn, "incident", incident_id, "system", "Выполнена пауза кампании в WB."
                )
            except ValueError:
                pass
        return result
    except WriteBlockedError as e:
        raise HTTPException(403, str(e))


@app.post("/incidents/{incident_id}/daily_limit")
def limit_incident(incident_id: int, limit_rub: float = Form(...)):
    db = get_db()
    with db.session() as conn:
        row = conn.execute("SELECT advert_id FROM incidents WHERE id = ?", (incident_id,)).fetchone()
    if not row:
        raise HTTPException(404)
    try:
        result = execute_daily_limit(int(row["advert_id"]), limit_rub, incident_id)
        with db.session() as conn:
            try:
                insert_case_message(
                    conn,
                    "incident",
                    incident_id,
                    "system",
                    f"Установлен дневной лимит {limit_rub} ₽ в WB.",
                )
            except ValueError:
                pass
        return result
    except WriteBlockedError as e:
        raise HTTPException(403, str(e))


@app.post("/drafts/{draft_id}/reject")
def reject_draft(draft_id: int):
    db = get_db()
    with db.session() as conn:
        conn.execute(
            "UPDATE campaign_drafts SET status = 'rejected', updated_at = ? WHERE id = ?",
            (utc_now_iso(), draft_id),
        )
    return JSONResponse({"ok": True})


@app.post("/drafts/{draft_id}/create")
def create_draft(draft_id: int):
    try:
        return execute_create_draft(draft_id)
    except WriteBlockedError as e:
        raise HTTPException(403, str(e))


@app.post("/api/run/review")
def api_run_review():
    enqueue_event("daily_review", {})
    return {"queued": True}


@app.post("/api/run/launch")
def api_run_launch():
    enqueue_event("daily_launch", {})
    return {"queued": True}
