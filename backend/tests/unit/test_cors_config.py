"""M7: CORS origins come from CORS_ORIGINS."""
import main


def test_cors_origins_default_and_env(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert main.cors_origins() == ["http://localhost:3000", "http://localhost:5173"]
    monkeypatch.setenv("CORS_ORIGINS", " http://a.test/ , http://b.test ,")
    assert main.cors_origins() == ["http://a.test", "http://b.test"]


def test_cors_allows_configured_origin_only(client):
    ok = client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    other = client.get("/api/v1/health", headers={"Origin": "http://evil.test"})
    assert "access-control-allow-origin" not in other.headers
