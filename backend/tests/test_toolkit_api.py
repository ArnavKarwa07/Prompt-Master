"""API integration tests for /api/v1/toolkit/* endpoints."""
from fastapi.testclient import TestClient
import pytest

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as tc:
        yield tc


def test_toolkit_status_and_metadata(client):
    r_status = client.get("/api/v1/toolkit/status")
    assert r_status.status_code == 200
    assert r_status.json()["vector_db_required"] is False

    r_rubrics = client.get("/api/v1/toolkit/rubrics")
    assert r_rubrics.status_code == 200
    assert len(r_rubrics.json()["rubrics"]) >= 7

    r_tmpls = client.get("/api/v1/toolkit/templates")
    assert r_tmpls.status_code == 200
    assert r_tmpls.json()["count"] >= 14

    r_kb = client.get("/api/v1/toolkit/knowledge")
    assert r_kb.status_code == 200
    assert len(r_kb.json()["documents"]) == 9

    r_src = client.get("/api/v1/toolkit/knowledge/sources")
    assert r_src.status_code == 200
    assert len(r_src.json()["sources"]) >= 7


def test_toolkit_lint_build_render_and_compare(client):
    r_lint = client.post("/api/v1/toolkit/lint", json={"prompt": "fix bug"})
    assert r_lint.status_code == 200
    assert r_lint.json()["evaluation_type"] == "deterministic"

    r_build = client.post(
        "/api/v1/toolkit/build",
        json={"requirements": {"objective": "Classify tickets", "output_format": "JSON"}},
    )
    assert r_build.status_code == 200
    assert "## Objective" in r_build.json()["prompt"]

    r_render = client.post(
        "/api/v1/toolkit/templates/render",
        json={"template_id": "general_task", "variables": {"objective": "Write release notes"}},
    )
    assert r_render.status_code == 200
    assert "Write release notes" in r_render.json()["rendered_prompt"]

    r_bad_render = client.post(
        "/api/v1/toolkit/templates/render",
        json={"template_id": "structured_extraction", "variables": {}},
    )
    assert r_bad_render.status_code == 400

    r_cmp = client.post(
        "/api/v1/toolkit/compare",
        json={
            "objective": "Extract JSON",
            "candidates": [
                {"label": "A", "prompt": "extract"},
                {"label": "B", "prompt": "Extract name from <doc> as valid JSON. Use null if absent."},
            ],
        },
    )
    assert r_cmp.status_code == 200
    assert r_cmp.json()["comparison_mode"] == "structural"
    assert r_cmp.json()["recommended_label"] == "B"


def test_toolkit_improve_returns_503_when_unconfigured(client):
    resp = client.post("/api/v1/toolkit/improve", json={"prompt": "summarize text"})
    assert resp.status_code == 503
