"""Tests for GET /health reporting, web UI serving, security headers, and XSS hygiene."""

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import FakeOllamaClient


def test_health_ok_and_degraded_states(
    client: TestClient, fake_ollama: FakeOllamaClient
) -> None:
    ok_resp = client.get("/health")
    assert ok_resp.status_code == 200
    assert ok_resp.json()["status"] == "ok"
    assert ok_resp.json()["api"] == "ok"
    assert ok_resp.json()["database"] == "ok"
    assert ok_resp.json()["ollama"] == "ok"
    assert ok_resp.json()["model_status"] == "available"

    fake_ollama.health_result = {
        "reachable": True,
        "model_available": False,
        "model": "llama3.2:3b",
        "error": "Model missing",
    }
    missing_resp = client.get("/health").json()
    assert missing_resp["status"] == "degraded"
    assert missing_resp["ollama"] == "ok"
    assert missing_resp["model_status"] == "missing"

    fake_ollama.health_result = {
        "reachable": False,
        "model_available": False,
        "model": "llama3.2:3b",
        "error": "Connection refused",
    }
    down_resp = client.get("/health").json()
    assert down_resp["status"] == "degraded"
    assert down_resp["ollama"] == "unreachable"
    assert down_resp["model_status"] == "unknown"


def test_web_ui_served_with_security_headers_and_no_innerhtml(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "CR Desk" in page.text
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in page.headers["content-security-policy"]

    js_resp = client.get("/static/app.js")
    assert js_resp.status_code == 200
    # Ensure user text is never injected with innerHTML/outerHTML in production JS
    app_js = Path("app/static/app.js").read_text(encoding="utf-8")
    code_lines = [line for line in app_js.splitlines() if not line.strip().startswith("//")]
    code_body = "\n".join(code_lines)
    assert "innerHTML" not in code_body
    assert "outerHTML" not in code_body
    assert "document.write" not in code_body
