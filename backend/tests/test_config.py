# Tests for settings that come from environment variables

from app.main import alloworigins


def test_local_origins_allowed_by_default(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert "http://localhost:3000" in alloworigins()


def test_origins_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://bruinplay.vercel.app/, https://www.bruinplay.com")
    assert alloworigins() == ["https://bruinplay.vercel.app", "https://www.bruinplay.com"]


def test_blank_setting_falls_back_to_local(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "")
    assert "http://localhost:3000" in alloworigins()


def test_browser_from_an_unlisted_site_gets_no_cors_header(client):
    ok = client.get("/sports", headers={"Origin": "http://localhost:3000"})
    other = client.get("/sports", headers={"Origin": "https://evil.example"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in other.headers
