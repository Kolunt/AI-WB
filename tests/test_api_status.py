from __future__ import annotations

from fastapi.testclient import TestClient

from ai_wb.api.app import app


def test_health_keys():
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    for key in (
        "ok",
        "last_budget_poll_at",
        "qdrant_ok",
        "memory_queue_pending",
        "last_crew_run_at",
    ):
        assert key in data


def test_api_status_shape():
    client = TestClient(app)
    r = client.get("/api/status")
    assert r.status_code == 200
    data = r.json()
    assert "freshness" in data
    assert "counts" in data
    assert "jobs" in data
    assert "poll_budgets" in data["jobs"]
    assert "campaigns" in data["counts"]
    assert "coverage" in data
    assert "readiness" in data
    assert "pipelines" in data
    assert "labels" in data
    assert "backfill" in data
    for key in ("pending", "api_limit", "cursor_end", "target_earliest_day", "job"):
        assert key in data["backfill"]


def test_status_page():
    client = TestClient(app)
    r = client.get("/status")
    assert r.status_code in (200, 503)
    if r.status_code == 200:
        assert 'id="root"' in r.text or "Статус агента" in r.text


def test_index_has_status_bar():
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code in (200, 503)
    if r.status_code == 200:
        assert 'id="root"' in r.text or 'id="status-bar"' in r.text
