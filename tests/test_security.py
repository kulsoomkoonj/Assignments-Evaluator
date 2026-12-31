import json

from tests.conftest import SAMPLE_CHECKLIST, SAMPLE_GRADING


def _extract(client, sample_rubric_text, headers=None):
    return client.post(
        "/api/extract-requirements",
        files={"file": ("sample_rubric.txt", sample_rubric_text, "text/plain")},
        headers=headers or {},
    )


def _grade(client, headers=None):
    return client.post(
        "/api/grade-assignment",
        files={
            "file": ("submission.txt", "Introduction and analysis.", "text/plain"),
            "requirements": (None, json.dumps(SAMPLE_CHECKLIST["checklist"])),
        },
        headers=headers or {},
    )


def test_server_key_fallback_off_by_default_even_if_key_configured(
    client, monkeypatch, sample_rubric_text, mock_gemini
):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.delenv("ALLOW_SERVER_API_KEY", raising=False)

    extract_response = _extract(client, sample_rubric_text)
    grade_response = _grade(client)

    assert extract_response.status_code == 403
    assert "Shared server API key usage is disabled" in extract_response.json()["detail"]
    assert grade_response.status_code == 403
    assert "Paste your own Gemini API key" in grade_response.json()["detail"]


def test_byo_key_works_when_server_fallback_disabled(
    client, monkeypatch, sample_rubric_text, mock_gemini
):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.delenv("ALLOW_SERVER_API_KEY", raising=False)

    extract_response = _extract(client, sample_rubric_text, headers={"x-api-key": "visitor-key"})
    grade_response = _grade(client, headers={"x-api-key": "visitor-key"})

    assert extract_response.status_code == 200
    assert extract_response.json() == SAMPLE_CHECKLIST
    assert grade_response.status_code == 200
    assert grade_response.json()["grade"] == SAMPLE_GRADING["grade"]


def test_enabled_fallback_allows_limited_anonymous_use(
    client, monkeypatch, sample_rubric_text, mock_gemini
):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.setenv("ALLOW_SERVER_API_KEY", "true")
    monkeypatch.setenv("SERVER_KEY_RATE_LIMIT_PER_MINUTE", "5")
    monkeypatch.setenv("SERVER_KEY_DAILY_QUOTA_PER_CLIENT", "10")
    monkeypatch.setenv("SERVER_KEY_GLOBAL_DAILY_CAP", "50")
    main.server_key_guard.reset()

    response = _extract(client, sample_rubric_text)
    assert response.status_code == 200
    assert response.json() == SAMPLE_CHECKLIST


def test_enabled_fallback_enforces_per_minute_rate_limit(
    client, monkeypatch, sample_rubric_text, mock_gemini
):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.setenv("ALLOW_SERVER_API_KEY", "1")
    monkeypatch.setenv("SERVER_KEY_RATE_LIMIT_PER_MINUTE", "2")
    monkeypatch.setenv("SERVER_KEY_DAILY_QUOTA_PER_CLIENT", "10")
    monkeypatch.setenv("SERVER_KEY_GLOBAL_DAILY_CAP", "50")
    main.server_key_guard.reset()

    assert _extract(client, sample_rubric_text).status_code == 200
    assert _extract(client, sample_rubric_text).status_code == 200

    limited = _extract(client, sample_rubric_text)
    assert limited.status_code == 429
    assert "Too many requests" in limited.json()["detail"]
    assert limited.headers.get("retry-after")


def test_enabled_fallback_enforces_per_client_daily_quota(
    client, monkeypatch, sample_rubric_text, mock_gemini
):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.setenv("ALLOW_SERVER_API_KEY", "yes")
    monkeypatch.setenv("SERVER_KEY_RATE_LIMIT_PER_MINUTE", "20")
    monkeypatch.setenv("SERVER_KEY_DAILY_QUOTA_PER_CLIENT", "2")
    monkeypatch.setenv("SERVER_KEY_GLOBAL_DAILY_CAP", "50")
    main.server_key_guard.reset()

    headers = {"x-forwarded-for": "203.0.113.10"}
    assert _extract(client, sample_rubric_text, headers=headers).status_code == 200
    assert _extract(client, sample_rubric_text, headers=headers).status_code == 200

    limited = _extract(client, sample_rubric_text, headers=headers)
    assert limited.status_code == 429
    assert "Daily usage quota" in limited.json()["detail"]

    other_client = _extract(
        client,
        sample_rubric_text,
        headers={"x-forwarded-for": "203.0.113.11"},
    )
    assert other_client.status_code == 200


def test_enabled_fallback_enforces_global_daily_cap(
    client, monkeypatch, sample_rubric_text, mock_gemini
):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.setenv("ALLOW_SERVER_API_KEY", "on")
    monkeypatch.setenv("SERVER_KEY_RATE_LIMIT_PER_MINUTE", "20")
    monkeypatch.setenv("SERVER_KEY_DAILY_QUOTA_PER_CLIENT", "20")
    monkeypatch.setenv("SERVER_KEY_GLOBAL_DAILY_CAP", "2")
    main.server_key_guard.reset()

    assert _extract(
        client, sample_rubric_text, headers={"x-forwarded-for": "198.51.100.1"}
    ).status_code == 200
    assert _extract(
        client, sample_rubric_text, headers={"x-forwarded-for": "198.51.100.2"}
    ).status_code == 200

    limited = _extract(
        client, sample_rubric_text, headers={"x-forwarded-for": "198.51.100.3"}
    )
    assert limited.status_code == 429
    assert "daily request cap" in limited.json()["detail"]


def test_byo_key_is_not_blocked_by_server_key_limits(
    client, monkeypatch, sample_rubric_text, mock_gemini
):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.setenv("ALLOW_SERVER_API_KEY", "true")
    monkeypatch.setenv("SERVER_KEY_RATE_LIMIT_PER_MINUTE", "1")
    monkeypatch.setenv("SERVER_KEY_DAILY_QUOTA_PER_CLIENT", "1")
    monkeypatch.setenv("SERVER_KEY_GLOBAL_DAILY_CAP", "1")
    main.server_key_guard.reset()

    assert _extract(client, sample_rubric_text).status_code == 200
    assert _extract(client, sample_rubric_text).status_code == 429

    byo = _extract(client, sample_rubric_text, headers={"x-api-key": "visitor-key"})
    assert byo.status_code == 200
    assert byo.json() == SAMPLE_CHECKLIST


def test_upload_type_limit_applies_to_byo_and_server_key_paths(
    client, monkeypatch, mock_gemini
):
    import main

    monkeypatch.setattr(main, "get_default_api_key", lambda: "server-key")
    monkeypatch.setenv("ALLOW_SERVER_API_KEY", "true")
    main.server_key_guard.reset()

    anonymous = client.post(
        "/api/extract-requirements",
        files={"file": ("notes.png", b"fake-image", "image/png")},
    )
    byo = client.post(
        "/api/extract-requirements",
        files={"file": ("notes.png", b"fake-image", "image/png")},
        headers={"x-api-key": "visitor-key"},
    )

    assert anonymous.status_code == 400
    assert "Unsupported file format" in anonymous.json()["detail"]
    assert byo.status_code == 400
    assert "Unsupported file format" in byo.json()["detail"]
