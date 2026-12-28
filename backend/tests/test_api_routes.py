"""API integration tests using FastAPI TestClient with mocked external services."""
from unittest.mock import AsyncMock, patch
import uuid

from fastapi.testclient import TestClient
import pytest

from app.core.auth import ClerkUser, clerk_user_id_to_uuid, get_current_user, get_optional_user
from app.core.supabase_client import get_optional_supabase_service, get_supabase_service
from app.main import app


USER_A = ClerkUser(id="user_alice", email="alice@example.com", first_name="Alice")
USER_B = ClerkUser(id="user_bob", email="bob@example.com", first_name="Bob")
PROJECT_A_ID = str(uuid.uuid4())
PROJECT_B_ID = str(uuid.uuid4())


@pytest.fixture
def client():
    app.dependency_overrides.clear()
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _make_mock_supabase():
    sb = AsyncMock()
    sb.ensure_user.return_value = {"id": clerk_user_id_to_uuid(USER_A.id)}
    sb.get_project.side_effect = lambda pid: {
        PROJECT_A_ID: {"id": PROJECT_A_ID, "name": "Alice Project", "user_id": clerk_user_id_to_uuid(USER_A.id)},
        PROJECT_B_ID: {"id": PROJECT_B_ID, "name": "Bob Project", "user_id": clerk_user_id_to_uuid(USER_B.id)},
    }.get(pid)
    sb.create_project.return_value = {"id": PROJECT_A_ID, "name": "New Project"}
    sb.get_user_projects.return_value = [{"id": PROJECT_A_ID, "name": "Alice Project"}]
    sb.list_project_files.return_value = [
        {"name": "spec.txt", "size": 120, "created_at": "2025-01-01T00:00:00Z", "path": "u/p/spec.txt"}
    ]
    sb.get_user_prompt_history_v2.return_value = []
    sb.save_prompt_history_v2.return_value = {"id": str(uuid.uuid4())}
    sb.enforce_global_prompt_cap_v2.return_value = 0
    return sb


# ============ Health & Metadata ============

def test_root_and_health_endpoints(client):
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert r_root.json()["health"] == "/health"

    r_health = client.get("/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body["status"] == "healthy"
    assert set(body["agents_available"]) == {"coding", "creative", "analyst", "general"}
    assert "services" in body
    assert "groq_configured" not in body["services"]
    assert body["services"]["llm_configured"] is False


def test_list_agents_works_without_groq_key(client):
    resp = client.get("/api/v1/prompts/agents")
    assert resp.status_code == 200
    agents = resp.json()["agents"]
    assert len(agents) == 4
    for agent in agents:
        assert "name" in agent and "description" in agent and "rubric" in agent


# ============ Prompt Optimization ============

def test_optimize_guest_mode_without_supabase(client):
    app.dependency_overrides[get_optional_user] = lambda: None
    app.dependency_overrides[get_optional_supabase_service] = lambda: None

    fake_result = {
        "prompt": "sort a list",
        "goal": "Python sorting",
        "agent": "coding",
        "routing": {"confidence": 1.0, "reasoning": "Agent manually selected by user"},
        "score": 60,
        "rubric_breakdown": {
            "language_specificity": 5,
            "context_completeness": 10,
            "requirements_clarity": 15,
            "constraints": 10,
            "error_handling": 10,
            "output_format": 10,
        },
        "rubric_weights": {
            "language_specificity": 15,
            "context_completeness": 20,
            "requirements_clarity": 20,
            "constraints": 15,
            "error_handling": 15,
            "output_format": 15,
        },
        "feedback": "Specify Python version and edge cases.",
        "optimized_prompt": "Write a Python 3.12 function to sort a list of dicts safely.",
        "retrieval_mode": "tfidf_fallback",
        "context_files_used": [],
        "error": None,
        "error_status_code": None,
    }

    with patch("app.api.routes.prompts.run_prompt_optimization", AsyncMock(return_value=fake_result)):
        resp = client.post(
            "/api/v1/prompts/optimize",
            json={"prompt": "sort a list", "goal": "Python sorting", "force_agent": "coding"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["agent"] == "coding"
    assert data["score"] == 60
    assert data["history_saved"] is False
    assert data["retrieval_mode"] == "tfidf_fallback"
    assert data["rubric_breakdown"]["language_specificity"] == 5


def test_optimize_validation_errors(client):
    assert (
        client.post("/api/v1/prompts/optimize", json={"prompt": "   ", "goal": "test"}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/prompts/optimize",
            json={"prompt": "hi", "goal": "test", "force_agent": "unknown"},
        ).status_code
        == 422
    )


def test_optimize_propagates_llm_error_status_code(client):
    app.dependency_overrides[get_optional_user] = lambda: None
    app.dependency_overrides[get_optional_supabase_service] = lambda: None

    fake_err = {
        "error": "LLM service is not configured.",
        "error_status_code": 503,
    }
    with patch("app.api.routes.prompts.run_prompt_optimization", AsyncMock(return_value=fake_err)):
        resp = client.post(
            "/api/v1/prompts/optimize",
            json={"prompt": "hello", "goal": "greet"},
        )
    assert resp.status_code == 503
    assert "not configured" in resp.json()["detail"]


def test_optimize_rejects_cross_user_project_id(client):
    sb = _make_mock_supabase()
    app.dependency_overrides[get_optional_user] = lambda: USER_A
    app.dependency_overrides[get_optional_supabase_service] = lambda: sb

    resp = client.post(
        "/api/v1/prompts/optimize",
        json={"prompt": "hello", "goal": "test", "project_id": PROJECT_B_ID},
    )
    assert resp.status_code == 403


# ============ Auth & Project Isolation ============

def test_protected_routes_require_auth(client):
    assert client.get("/api/v1/projects").status_code == 401
    assert client.post("/api/v1/projects", json={"name": "Demo"}).status_code == 401
    assert client.get("/api/v1/history").status_code == 401


def test_projects_crud_and_isolation(client):
    sb = _make_mock_supabase()
    app.dependency_overrides[get_current_user] = lambda: USER_A
    app.dependency_overrides[get_supabase_service] = lambda: sb

    # Create
    r_create = client.post("/api/v1/projects", json={"name": "New Project"})
    assert r_create.status_code == 201
    assert r_create.json()["id"] == PROJECT_A_ID

    # List
    assert len(client.get("/api/v1/projects").json()["projects"]) == 1

    # Invalid UUID -> 400
    assert client.get("/api/v1/projects/not-a-uuid").status_code == 400

    # Cross-user project -> 403
    assert client.get(f"/api/v1/projects/{PROJECT_B_ID}").status_code == 403
    assert client.delete(f"/api/v1/projects/{PROJECT_B_ID}").status_code == 403

    # Unknown project -> 404
    assert client.get(f"/api/v1/projects/{uuid.uuid4()}").status_code == 404

    # Delete own project passes user_id for storage cleanup
    r_del = client.delete(f"/api/v1/projects/{PROJECT_A_ID}")
    assert r_del.status_code == 200
    sb.delete_project.assert_awaited_once_with(PROJECT_A_ID, user_id=USER_A.id)


def test_project_file_upload_list_and_delete(client):
    sb = _make_mock_supabase()
    sb.upload_file.return_value = "u/p/notes.txt"
    app.dependency_overrides[get_current_user] = lambda: USER_A
    app.dependency_overrides[get_supabase_service] = lambda: sb

    # Valid upload
    r_up = client.post(
        f"/api/v1/projects/{PROJECT_A_ID}/upload",
        files={"file": ("notes.txt", b"Architecture notes for Prompt Master.", "text/plain")},
    )
    assert r_up.status_code == 200
    up_body = r_up.json()
    assert up_body["filename"] == "notes.txt"
    assert up_body["status"] == "stored_without_embeddings"
    assert up_body["chunks_created"] == 1

    # Unsupported extension -> 400
    r_bad = client.post(
        f"/api/v1/projects/{PROJECT_A_ID}/upload",
        files={"file": ("photo.png", b"\x89PNG", "image/png")},
    )
    assert r_bad.status_code == 400

    # Cross-user upload -> 403
    r_forbid = client.post(
        f"/api/v1/projects/{PROJECT_B_ID}/upload",
        files={"file": ("notes.txt", b"hi", "text/plain")},
    )
    assert r_forbid.status_code == 403

    # List files
    r_list = client.get(f"/api/v1/projects/{PROJECT_A_ID}/files")
    assert r_list.status_code == 200
    assert r_list.json()["files"][0]["name"] == "spec.txt"

    # Delete file
    r_del = client.delete(f"/api/v1/projects/{PROJECT_A_ID}/files/spec.txt")
    assert r_del.status_code == 200
    sb.delete_project_file.assert_awaited_once_with(USER_A.id, PROJECT_A_ID, "spec.txt")


def test_history_checks_project_ownership_and_limit_bounds(client):
    sb = _make_mock_supabase()
    app.dependency_overrides[get_current_user] = lambda: USER_A
    app.dependency_overrides[get_supabase_service] = lambda: sb

    assert client.get(f"/api/v1/history?project_id={PROJECT_B_ID}").status_code == 403
    assert client.get("/api/v1/history?limit=999").status_code == 422
    assert client.get("/api/v1/history?project_id=bad-id").status_code == 400

    r_ok = client.get(f"/api/v1/history?limit=5&project_id={PROJECT_A_ID}")
    assert r_ok.status_code == 200
    assert r_ok.json()["history"] == []
