import json

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import main
from tests.conftest import SAMPLE_CHECKLIST, SAMPLE_GRADING


def test_checklist_schema_accepts_sample_payload():
    validated = main.ChecklistResponse.model_validate(SAMPLE_CHECKLIST)
    dumped = validated.model_dump()
    assert dumped["checklist"][0]["requirement"] == "Introduction"
    assert dumped["checklist"][0]["max_marks"] == 20


def test_checklist_schema_rejects_extra_fields():
    payload = json.loads(json.dumps(SAMPLE_CHECKLIST))
    payload["unexpected"] = True
    with pytest.raises(ValidationError):
        main.ChecklistResponse.model_validate(payload)


def test_checklist_schema_rejects_empty_list():
    with pytest.raises(ValidationError):
        main.ChecklistResponse.model_validate({"checklist": []})


def test_checklist_schema_rejects_invalid_category():
    payload = json.loads(json.dumps(SAMPLE_CHECKLIST))
    payload["checklist"][0]["category"] = "Bonus"
    with pytest.raises(ValidationError):
        main.ChecklistResponse.model_validate(payload)


def test_grading_schema_accepts_sample_payload():
    validated = main.GradingResponse.model_validate(SAMPLE_GRADING)
    assert validated.grade == "B+"
    assert validated.results[2].status == "missing"


def test_grading_schema_rejects_invalid_status():
    payload = json.loads(json.dumps(SAMPLE_GRADING))
    payload["results"][0]["status"] = "complete"
    with pytest.raises(ValidationError):
        main.GradingResponse.model_validate(payload)


def test_grading_schema_rejects_marks_above_max():
    payload = json.loads(json.dumps(SAMPLE_GRADING))
    payload["results"][0]["marks_obtained"] = 25
    with pytest.raises(ValidationError):
        main.GradingResponse.model_validate(payload)


def test_grading_schema_rejects_missing_with_nonzero_marks():
    payload = json.loads(json.dumps(SAMPLE_GRADING))
    payload["results"][2]["marks_obtained"] = 10
    with pytest.raises(ValidationError):
        main.GradingResponse.model_validate(payload)


def test_validate_model_payload_rejects_schema_mismatch():
    with pytest.raises(HTTPException) as exc:
        main.validate_model_payload(
            json.dumps({"checklist": [{"id": 1}]}),
            main.ChecklistResponse,
            "schema mismatch",
        )
    assert exc.value.status_code == 502
    assert "schema mismatch" in exc.value.detail


def test_extract_requirements_retries_invalid_schema_then_succeeds(
    client, monkeypatch, sample_rubric_text
):
    attempts = {"count": 0}

    async def flaky_query(prompt: str, api_key: str) -> str:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return json.dumps({"checklist": [{"id": 1, "requirement": "Intro"}]})
        return json.dumps(SAMPLE_CHECKLIST)

    monkeypatch.setattr(main, "query_gemini_api", flaky_query)
    response = client.post(
        "/api/extract-requirements",
        files={"file": ("sample_rubric.txt", sample_rubric_text, "text/plain")},
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 200
    assert response.json() == SAMPLE_CHECKLIST
    assert attempts["count"] == 2


def test_extract_requirements_returns_clear_error_after_invalid_schema(
    client, monkeypatch, sample_rubric_text
):
    async def invalid_query(prompt: str, api_key: str) -> str:
        return json.dumps({"items": []})

    monkeypatch.setattr(main, "query_gemini_api", invalid_query)
    response = client.post(
        "/api/extract-requirements",
        files={"file": ("sample_rubric.txt", sample_rubric_text, "text/plain")},
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 502
    assert "did not match the required schema" in response.json()["detail"]


def test_grade_assignment_returns_clear_error_for_invalid_json(client, monkeypatch):
    async def invalid_query(prompt: str, api_key: str) -> str:
        return "not-json"

    monkeypatch.setattr(main, "query_gemini_api", invalid_query)
    response = client.post(
        "/api/grade-assignment",
        files={
            "file": ("submission.txt", "Introduction and analysis.", "text/plain"),
            "requirements": (None, json.dumps(SAMPLE_CHECKLIST["checklist"])),
        },
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 502
    assert "did not match the required schema" in response.json()["detail"]


def test_grade_assignment_rejects_invalid_requirement_items(client, mock_gemini):
    response = client.post(
        "/api/grade-assignment",
        files={
            "file": ("submission.txt", "Introduction and analysis.", "text/plain"),
            "requirements": (None, json.dumps([{"id": 1, "requirement": "Intro"}])),
        },
        headers={"x-api-key": "test-key"},
    )
    assert response.status_code == 400
    assert "Invalid requirements JSON" in response.json()["detail"]
