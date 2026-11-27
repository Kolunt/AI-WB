from __future__ import annotations

import httpx
import respx

from ai_wb.llm.gigachat_auth import clear_token_cache, get_access_token


@respx.mock
def test_oauth_caches_token(monkeypatch):
    clear_token_cache()
    import ai_wb.llm.gigachat_auth as auth_mod
    import ai_wb.settings as settings_mod

    oauth_url = "https://oauth.test/token"
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(
            gigachat_credentials="cred-12345678",
            gigachat_oauth_url=oauth_url,
            gigachat_scope="GIGACHAT_API_PERS",
        ),
    )
    monkeypatch.setattr(auth_mod, "get_settings", settings_mod.get_settings)
    route = respx.post(oauth_url).mock(
        return_value=httpx.Response(
            200,
            json={"access_token": "tok-abc", "expires_in": 1800},
        )
    )
    t1 = get_access_token()
    t2 = get_access_token()
    assert t1 == "tok-abc"
    assert t2 == "tok-abc"
    assert route.call_count == 1


@respx.mock
def test_oauth_force_refresh(monkeypatch):
    clear_token_cache()
    import ai_wb.llm.gigachat_auth as auth_mod
    import ai_wb.settings as settings_mod

    oauth_url = "https://oauth.test/token"
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(
            gigachat_credentials="cred-12345678",
            gigachat_oauth_url=oauth_url,
        ),
    )
    monkeypatch.setattr(auth_mod, "get_settings", settings_mod.get_settings)
    route = respx.post(oauth_url).mock(
        return_value=httpx.Response(200, json={"access_token": "tok1", "expires_in": 1800})
    )
    get_access_token()
    get_access_token(force_refresh=True)
    assert route.call_count == 2
