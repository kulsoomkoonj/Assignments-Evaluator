import io
import json

from tests.conftest import SAMPLE_CHECKLIST, SAMPLE_GRADING


def test_index_serves_frontend(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Gradely AI" in response.text


def test_config_reports_missing_api_key(client):
    response = client.get("/api/config")
    assert response.status_code == 200
    payload = response.json()
    assert payload["has_api_key"] is False
    assert payload["server_key_fallback_enabled"] is False
    assert payload["requires_client_key"] is True


def test_config_hides_server_key_when_fallback_disabled(client, monkeypatch):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.delenv("ALLOW_SERVER_API_KEY", raising=False)
    response = client.get("/api/config")
    assert response.status_code == 200
    payload = response.json()
    assert payload["has_api_key"] is False
    assert payload["server_key_fallback_enabled"] is False
    assert payload["requires_client_key"] is True


def test_config_reports_configured_api_key_when_fallback_enabled(client, monkeypatch):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.setenv("ALLOW_SERVER_API_KEY", "true")
    response = client.get("/api/config")
    assert response.status_code == 200
    payload = response.json()
    assert payload["has_api_key"] is True
    assert payload["server_key_fallback_enabled"] is True
    assert payload["requires_client_key"] is False


def test_cors_allows_vercel_origin(client):
    response = client.get(
        "/api/config",
        headers={"Origin": "https://assignments-evaluator.vercel.app"},
    )
    assert response.status_code == 200
    assert (
        response.headers.get("access-control-allow-origin")
        == "https://assignments-evaluator.vercel.app"
    )


def test_cors_rejects_unknown_origin(client):
    response = client.get(
        "/api/config",
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_extract_requirements_requires_api_key(client, sample_rubric_text):
    response = client.post(
        "/api/extract-requirements",
        files={"file": ("sample_rubric.txt", sample_rubric_text, "text/plain")},
    )
    assert response.status_code == 401
    assert "Gemini API key is required" in response.json()["detail"]


def test_extract_requirements_success(client, mock_gemini, sample_rubric_text):
    response = client.post(
        "/api/extract-requirements",
        files={"file": ("sample_rubric.txt", sample_rubric_text, "text/plain")},
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 200
    assert response.json() == SAMPLE_CHECKLIST


def test_extract_requirements_rejects_empty_file(client, mock_gemini):
    response = client.post(
        "/api/extract-requirements",
        files={"file": ("empty.txt", "   \n", "text/plain")},
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_extract_requirements_rejects_unsupported_format(client, mock_gemini):
    response = client.post(
        "/api/extract-requirements",
        files={"file": ("notes.png", b"fake-image", "image/png")},
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 400
    assert "Unsupported file format" in response.json()["detail"]


def test_extract_requirements_rejects_oversized_upload(client, mock_gemini, monkeypatch):
    import main

    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    oversized = b"a" * (1024 * 1024 + 1)
    response = client.post(
        "/api/extract-requirements",
        files={"file": ("large.txt", oversized, "text/plain")},
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 413
    assert "size limit" in response.json()["detail"]
    assert main.get_max_upload_bytes() == 1024 * 1024


def test_extract_requirements_parses_fenced_gemini_json(client, monkeypatch, sample_rubric_text):
    import main

    async def fenced_query(prompt: str, api_key: str) -> str:
        return "```json\n" + json.dumps(SAMPLE_CHECKLIST) + "\n```"

    monkeypatch.setattr(main, "query_gemini_api", fenced_query)
    response = client.post(
        "/api/extract-requirements",
        files={"file": ("sample_rubric.txt", sample_rubric_text, "text/plain")},
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 200
    assert response.json()["checklist"][0]["requirement"] == "Introduction"


def test_grade_assignment_requires_api_key(client):
    response = client.post(
        "/api/grade-assignment",
        files={
            "file": ("submission.txt", "Introduction and analysis.", "text/plain"),
            "requirements": (None, json.dumps(SAMPLE_CHECKLIST["checklist"])),
        },
    )
    assert response.status_code == 401
    assert "Gemini API key is required" in response.json()["detail"]


def test_grade_assignment_rejects_invalid_requirements_json(client, mock_gemini):
    response = client.post(
        "/api/grade-assignment",
        files={
            "file": ("submission.txt", "Introduction and analysis.", "text/plain"),
            "requirements": (None, "{not-json"),
        },
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 400
    assert "Invalid requirements JSON" in response.json()["detail"]


def test_grade_assignment_success(client, mock_gemini):
    submission = (
        "This report examines assignment compliance.\n"
        "The results show a steady increase.\n"
    )
    response = client.post(
        "/api/grade-assignment",
        files={
            "file": ("submission.txt", submission, "text/plain"),
            "requirements": (None, json.dumps(SAMPLE_CHECKLIST["checklist"])),
        },
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["grade"] == SAMPLE_GRADING["grade"]
    assert payload["results"][2]["status"] == "missing"


def test_grade_assignment_rejects_empty_submission(client, mock_gemini):
    response = client.post(
        "/api/grade-assignment",
        files={
            "file": ("submission.txt", "\n", "text/plain"),
            "requirements": (None, json.dumps(SAMPLE_CHECKLIST["checklist"])),
        },
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_normal_assignment_upload_is_accepted(client, mock_gemini):
    # A typical text submission is well under the default 10 MB cap.
    submission = io.BytesIO(b"Introduction\nAnalysis with charts\nConclusion\n")
    response = client.post(
        "/api/grade-assignment",
        files={
            "file": ("submission.txt", submission, "text/plain"),
            "requirements": (None, json.dumps(SAMPLE_CHECKLIST["checklist"])),
        },
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 200
