from __future__ import annotations

from fastapi.testclient import TestClient

from ai_wb.api.app import app
from ai_wb.config_overrides import clear_agents_override, clear_policy_override
from ai_wb.store.db import Database


def test_settings_get_shape(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod
    import ai_wb.settings as settings_mod

    db_mod._db = db
    s = settings_mod.Settings(database_path=db_path, wb_token="secret-token-xyz")
    monkeypatch.setattr(settings_mod, "get_settings", lambda: s)
    import ai_wb.api.routes_settings as rs_mod

    monkeypatch.setattr(rs_mod, "get_settings", lambda: s)
    client = TestClient(app)
    r = client.get("/api/settings")
    assert r.status_code == 200
    data = r.json()
    assert "connections" in data
    assert data["connections"]["wb"]["configured"] is True
    assert "secret-token-xyz" not in str(data)
    assert data["connections"]["wb"]["preview_last4"] == "…-xyz"
    assert "policy" in data and "llm_routes" in data and "agents" in data
    assert "review_incident" in data["agents"]["effective"]["crews"]
    assert "catalog" in data["agents"]
    assert any(c["id"] == "launch" for c in data["agents"]["catalog"]["crews"])
    assert "llm_usage" in data
    assert "data" in data and "chart_default_days" in data["data"]


def test_settings_connections_secret_previews(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.api.routes_settings as rs_mod
    import ai_wb.settings as settings_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    s = settings_mod.Settings(
        database_path=db_path,
        gigachat_credentials="abcd-efgh-ijkl",
        gigachat_model="GigaChat-Pro",
        qdrant_api_key="secret-qkey-99",
        smtp_password="smtp-pass-xy",
        max_webhook_secret="whsec-1234",
    )
    monkeypatch.setattr(settings_mod, "get_settings", lambda: s)
    monkeypatch.setattr(rs_mod, "get_settings", lambda: s)
    client = TestClient(app)
    data = client.get("/api/settings").json()
    gc = data["connections"]["gigachat"]
    assert gc["configured"] is True
    assert gc["model"] == "GigaChat-Pro"
    assert data["connections"]["qdrant"]["api_key_preview"] is not None
    assert str(data["connections"]["qdrant"]["api_key_preview"]).endswith("99")
    assert data["connections"]["smtp"]["password_configured"] is True
    assert data["connections"]["smtp"]["password_preview"] is not None
    assert data["connections"]["max"]["webhook_secret"]["configured"] is True


def test_patch_policy_override(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    policy_file = tmp_path / "policy.yaml"
    policy_file.write_text("stats_poll_window_days: 7\n", encoding="utf-8")
    import ai_wb.store.db as db_mod
    import ai_wb.settings as settings_mod

    db_mod._db = db
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, policy_path=policy_file),
    )
    client = TestClient(app)
    r = client.patch("/api/settings/policy", json={"stats_poll_window_days": 21})
    assert r.status_code == 200
    assert r.json()["source"] == "yaml+override"
    assert r.json()["effective"]["stats_poll_window_days"] == 21
    g = client.get("/api/settings")
    assert g.json()["policy"]["source"] == "yaml+override"
    clear_policy_override()


def test_patch_env_writes_file(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    env_path.write_text("OTHER=1\n", encoding="utf-8")
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.api.routes_settings as rs_mod
    import ai_wb.store.db as db_mod
    import ai_wb.settings as settings_mod

    db_mod._db = db
    monkeypatch.setattr(rs_mod, "default_env_path", lambda: env_path)
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path),
    )
    client = TestClient(app)
    r = client.patch("/api/settings/env", json={"values": {"TZ": "UTC"}})
    assert r.status_code == 200
    assert r.json()["restart_required"] is True
    text = env_path.read_text(encoding="utf-8")
    assert "OTHER=1" in text
    assert "TZ=UTC" in text
    assert "UTC" not in r.json().get("previews", {}).get("TZ", "full")


def test_agents_catalog_and_patch(tmp_path, monkeypatch, project_root):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod
    import ai_wb.settings as settings_mod

    db_mod._db = db
    agents_path = project_root / "agents.yaml"
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, agents_path=agents_path),
    )
    client = TestClient(app)
    cat = client.get("/api/settings/agents/catalog")
    assert cat.status_code == 200
    body = cat.json()
    assert "tools" in body and "crews" in body and "recommended_actions" in body
    assert any(c["id"] == "launch" for c in body["crews"])

    r = client.patch(
        "/api/settings/agents",
        json={"crews": {"review_incident": {"label": "Тестовый заголовок"}}},
    )
    assert r.status_code == 200
    assert r.json()["effective"]["crews"]["review_incident"]["label"] == "Тестовый заголовок"

    d = client.delete("/api/settings/agents")
    assert d.status_code == 200
    assert d.json()["source"] == "yaml"
    clear_agents_override()
