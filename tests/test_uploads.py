import json

import pytest
from fastapi import HTTPException

import main
from tests.conftest import SAMPLE_CHECKLIST


@pytest.mark.parametrize(
    ("filename", "modern"),
    [
        ("legacy.doc", ".docx"),
        ("slides.ppt", ".pptx"),
        ("grades.xls", ".xlsx"),
    ],
)
def test_extract_text_rejects_legacy_office_formats(tmp_path, filename, modern):
    path = tmp_path / filename
    path.write_bytes(b"legacy-office-bytes")
    with pytest.raises(HTTPException) as exc:
        main.extract_text(str(path), filename)
    assert exc.value.status_code == 400
    assert "not supported" in exc.value.detail
    assert modern in exc.value.detail


@pytest.mark.parametrize("filename", ["legacy.doc", "slides.ppt", "grades.xls"])
def test_extract_requirements_rejects_legacy_office_uploads(client, mock_gemini, filename):
    response = client.post(
        "/api/extract-requirements",
        files={"file": (filename, b"legacy-office-bytes", "application/octet-stream")},
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "Legacy" in detail
    assert "not supported" in detail


def test_extract_text_caps_extracted_length(tmp_path, monkeypatch):
    monkeypatch.setenv("MAX_EXTRACTED_CHARS", "20")
    path = tmp_path / "long.txt"
    path.write_text("abcdefghijklmnopqrstuvwxyz", encoding="utf-8")
    with pytest.raises(HTTPException) as exc:
        main.extract_text(str(path), "long.txt")
    assert exc.value.status_code == 400
    assert "character limit" in exc.value.detail


def test_extract_requirements_rejects_overlong_extracted_text(
    client, mock_gemini, monkeypatch
):
    monkeypatch.setenv("MAX_EXTRACTED_CHARS", "25")
    response = client.post(
        "/api/extract-requirements",
        files={"file": ("long.txt", "x" * 40, "text/plain")},
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 400
    assert "character limit" in response.json()["detail"]


def test_grade_assignment_rejects_overlong_extracted_text(client, mock_gemini, monkeypatch):
    monkeypatch.setenv("MAX_EXTRACTED_CHARS", "25")
    response = client.post(
        "/api/grade-assignment",
        files={
            "file": ("submission.txt", "y" * 40, "text/plain"),
            "requirements": (None, json.dumps(SAMPLE_CHECKLIST["checklist"])),
        },
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 400
    assert "character limit" in response.json()["detail"]


def test_get_max_extracted_chars_default(monkeypatch):
    monkeypatch.delenv("MAX_EXTRACTED_CHARS", raising=False)
    assert main.get_max_extracted_chars() == main.DEFAULT_MAX_EXTRACTED_CHARS


def test_get_max_extracted_chars_invalid_falls_back(monkeypatch):
    monkeypatch.setenv("MAX_EXTRACTED_CHARS", "nope")
    assert main.get_max_extracted_chars() == main.DEFAULT_MAX_EXTRACTED_CHARS


def test_page_title_is_gradely_ai(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "<title>Gradely AI</title>" in response.text
    assert "AI Assignment Checker" not in response.text
    assert main.app.title == "Gradely AI"
