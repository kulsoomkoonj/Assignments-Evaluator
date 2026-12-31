import json
from pathlib import Path

import pytest
from fastapi import HTTPException

import main


def test_sample_rubric_file_contains_requirements(sample_rubric_text):
    assert "Requirement 1: Introduction Section" in sample_rubric_text
    assert "Max marks: 20" in sample_rubric_text
    assert Path("requirements_test.txt").exists() is False


def test_get_allowed_origins_defaults(monkeypatch):
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    origins = main.get_allowed_origins()
    assert "http://localhost:8000" in origins
    assert "http://127.0.0.1:8000" in origins
    assert "https://assignments-evaluator.vercel.app" in origins
    assert "*" not in origins


def test_get_allowed_origins_from_env(monkeypatch):
    monkeypatch.setenv(
        "ALLOWED_ORIGINS",
        " https://example.com/ , http://localhost:8000 ",
    )
    assert main.get_allowed_origins() == [
        "https://example.com",
        "http://localhost:8000",
    ]


def test_get_allowed_origins_rejects_wildcard(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    origins = main.get_allowed_origins()
    assert "*" not in origins
    assert origins == main.DEFAULT_ALLOWED_ORIGINS


def test_get_max_upload_bytes_default(monkeypatch):
    monkeypatch.delenv("MAX_UPLOAD_MB", raising=False)
    assert main.get_max_upload_bytes() == 10 * 1024 * 1024


def test_get_max_upload_bytes_from_env(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "2")
    assert main.get_max_upload_bytes() == 2 * 1024 * 1024


def test_get_max_upload_bytes_invalid_falls_back(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "not-a-number")
    assert main.get_max_upload_bytes() == 10 * 1024 * 1024


def test_parse_model_json_plain_object():
    payload = {"checklist": [{"id": 1, "requirement": "Intro"}]}
    assert main.parse_model_json(json.dumps(payload), "bad json") == payload


def test_parse_model_json_strips_markdown_fences():
    payload = {"grade": "A", "overall_score": 92}
    wrapped = "```json\n" + json.dumps(payload) + "\n```"
    assert main.parse_model_json(wrapped, "bad json") == payload


def test_parse_model_json_rejects_invalid_payload():
    with pytest.raises(HTTPException) as exc:
        main.parse_model_json("not json", "Failed to parse grading response")
    assert exc.value.status_code == 500
    assert "Failed to parse grading response" in exc.value.detail


def test_extract_text_from_txt(tmp_path):
    path = tmp_path / "rubric.txt"
    path.write_text("Requirement 1: Introduction", encoding="utf-8")
    assert main.extract_text(str(path), "rubric.txt") == "Requirement 1: Introduction"


def test_extract_text_from_markdown(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text("# Rubric\nInclude a conclusion.", encoding="utf-8")
    assert "Include a conclusion." in main.extract_text(str(path), "notes.md")


def test_extract_text_from_docx(tmp_path):
    import docx

    path = tmp_path / "brief.docx"
    document = docx.Document()
    document.add_paragraph("Students must include a methodology section.")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Criterion"
    table.rows[0].cells[1].text = "Marks"
    document.save(path)

    text = main.extract_text(str(path), "brief.docx")
    assert "methodology section" in text
    assert "Criterion | Marks" in text


def test_extract_text_from_xlsx(tmp_path):
    import openpyxl

    path = tmp_path / "rubric.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Criteria"
    sheet["A1"] = "Introduction"
    sheet["B1"] = 20
    workbook.save(path)

    text = main.extract_text(str(path), "rubric.xlsx")
    assert "Sheet: Criteria" in text
    assert "Introduction | 20" in text


def test_extract_text_rejects_unsupported_format(tmp_path):
    path = tmp_path / "image.png"
    path.write_bytes(b"not-a-document")
    with pytest.raises(HTTPException) as exc:
        main.extract_text(str(path), "image.png")
    assert exc.value.status_code == 400
    assert "Unsupported file format" in exc.value.detail


def test_get_default_api_key_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "env-key")
    monkeypatch.setattr(main, "__file__", str(tmp_path / "main.py"))
    assert main.get_default_api_key() == "env-key"


def test_get_default_api_key_from_dotenv(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    (tmp_path / ".env").write_text('GEMINI_API_KEY="file-key"\n', encoding="utf-8")
    monkeypatch.setattr(main, "__file__", str(tmp_path / "main.py"))
    assert main.get_default_api_key() == "file-key"


def test_get_default_api_key_missing(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(main, "__file__", str(tmp_path / "main.py"))
    assert main.get_default_api_key() is None


def test_server_key_fallback_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ALLOW_SERVER_API_KEY", raising=False)
    assert main.is_server_key_fallback_enabled() is False


def test_server_key_fallback_enabled_from_env(monkeypatch):
    monkeypatch.setenv("ALLOW_SERVER_API_KEY", "true")
    assert main.is_server_key_fallback_enabled() is True


def test_validate_upload_type_accepts_documents():
    assert main.validate_upload_type("rubric.PDF") == ".pdf"
    assert main.validate_upload_type("notes.md") == ".md"


def test_validate_upload_type_rejects_images():
    with pytest.raises(HTTPException) as exc:
        main.validate_upload_type("photo.png")
    assert exc.value.status_code == 400
    assert "Unsupported file format" in exc.value.detail
