import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main


SAMPLE_CHECKLIST = {
    "checklist": [
        {
            "id": 1,
            "requirement": "Introduction",
            "description": "Brief introduction of the topic.",
            "category": "Content",
            "max_marks": 20,
        },
        {
            "id": 2,
            "requirement": "Data Analysis",
            "description": "Clear analysis with charts.",
            "category": "Technical",
            "max_marks": 50,
        },
        {
            "id": 3,
            "requirement": "Conclusion",
            "description": "Summarize findings.",
            "category": "Structure",
            "max_marks": 30,
        },
    ]
}

SAMPLE_GRADING = {
    "overall_score": 78.0,
    "total_possible_score": 100.0,
    "grade": "B+",
    "overall_feedback": "The submission covers the core sections with uneven depth.",
    "suggestions": ["Add charts to the analysis section"],
    "results": [
        {
            "id": 1,
            "requirement": "Introduction",
            "status": "fulfilled",
            "marks_obtained": 18.0,
            "max_marks": 20.0,
            "feedback": "The introduction states the topic clearly.",
            "evidence": "This report examines assignment compliance.",
        },
        {
            "id": 2,
            "requirement": "Data Analysis",
            "status": "partially_fulfilled",
            "marks_obtained": 30.0,
            "max_marks": 50.0,
            "feedback": "Analysis is present but charts are missing.",
            "evidence": "The results show a steady increase.",
        },
        {
            "id": 3,
            "requirement": "Conclusion",
            "status": "missing",
            "marks_obtained": 0.0,
            "max_marks": 30.0,
            "feedback": "No concluding summary was found.",
            "evidence": "",
        },
    ],
}


@pytest.fixture
def sample_rubric_text() -> str:
    return Path("sample_rubric.txt").read_text(encoding="utf-8")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ALLOW_SERVER_API_KEY", raising=False)
    monkeypatch.setattr(main, "get_default_api_key", lambda: None)
    main.server_key_guard.reset()
    return TestClient(main.app)


@pytest.fixture
def mock_gemini(monkeypatch):
    async def fake_query(prompt: str, api_key: str) -> str:
        if "Student's Assignment Submission" in prompt:
            return json.dumps(SAMPLE_GRADING)
        return json.dumps(SAMPLE_CHECKLIST)

    monkeypatch.setattr(main, "query_gemini_api", fake_query)
    return fake_query
