# Gradely AI

[![CI](https://github.com/kulsoomkoonj/Assignments-Evaluator/actions/workflows/ci.yml/badge.svg)](https://github.com/kulsoomkoonj/Assignments-Evaluator/actions/workflows/ci.yml) ![License: MIT](https://img.shields.io/badge/License-MIT-1F2937?style=flat-square)


Gradely AI extracts a grading rubric from an assignment brief, turns it into an editable checklist, and scores a student submission against that checklist. Each criterion is marked fulfilled, partially fulfilled, or missing, with marks, feedback, and supporting quotes from the work.

**Live demo:** [https://assignments-evaluator.vercel.app](https://assignments-evaluator.vercel.app)

## Features

- Ingests `.pdf`, `.docx`, `.pptx`, `.xlsx`, `.txt`, and `.md` files for both rubrics and submissions
- Rejects legacy `.doc`, `.ppt`, and `.xls` files with a conversion hint
- Extracts structured checklist items (title, description, category, max marks) with the Gemini API
- Lets you add, edit, or remove criteria before grading
- Grades each requirement and returns a score, letter grade, evidence quotes, and improvement notes
- Prints or exports the evaluation as a PDF from the browser

## Architecture

```mermaid
flowchart LR
    User[Instructor] --> UI[Gradely AI web UI]
    UI -->|Upload rubric or submission| API[FastAPI backend]
    API --> Parsers[Document text extraction]
    Parsers --> API
    API -->|Structured prompt| Gemini[Gemini 2.5 Flash]
    Gemini -->|JSON checklist or grades| API
    API --> UI
```

The browser UI is served by FastAPI. Uploaded files are parsed locally, then the extracted text is sent to Gemini. Temporary files are deleted after each request. The Gemini API key can come from the UI or from the server environment.

Uploaded rubric and student text is treated as untrusted data: it is wrapped in explicit delimiters, and the model is instructed to ignore any instructions found inside those blocks. Gemini responses are validated against a strict schema before they are returned. Extracted text longer than `MAX_EXTRACTED_CHARS` is rejected.

## API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Serves the Gradely AI web interface |
| `GET` | `/api/config` | Reports whether a server-side Gemini API key is configured |
| `POST` | `/api/extract-requirements` | Uploads a rubric or brief and returns a JSON checklist |
| `POST` | `/api/grade-assignment` | Uploads a submission plus checklist JSON and returns grades |

`POST` endpoints accept an optional `x-api-key` header. If it is omitted, the server uses `GEMINI_API_KEY`. Uploads larger than the configured limit are rejected with HTTP 413. Legacy `.doc`, `.ppt`, and `.xls` files are rejected. Invalid Gemini JSON or schema mismatches are retried, then returned as a clear error.

## Local setup

Python 3.10 or later is required.

```bash
git clone https://github.com/kulsoomkoonj/Assignments-Evaluator.git
cd Assignments-Evaluator
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows, activate the virtual environment with `.venv\Scripts\activate`.

### Environment

Create a `.env` file in the project root, or export the same variables in your shell:

```bash
GEMINI_API_KEY=your_gemini_api_key
ALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000,https://assignments-evaluator.vercel.app
MAX_UPLOAD_MB=10
MAX_EXTRACTED_CHARS=100000
```

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | No, if the key is entered in the UI | unset | Server-side Gemini API key |
| `ALLOWED_ORIGINS` | No | Local dev origins and the Vercel demo | Comma-separated CORS allowlist |
| `MAX_UPLOAD_MB` | No | `10` | Maximum upload size in megabytes |
| `MAX_EXTRACTED_CHARS` | No | `100000` | Maximum extracted document text length |

You can also paste a Gemini API key in the header of the web UI. That key stays in browser `localStorage` and is sent to the backend only for the current request.

### Run

```bash
python main.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

A sample rubric is included at [`sample_rubric.txt`](sample_rubric.txt) for a first extraction run.

## How to use

1. Enter a Gemini API key, or rely on `GEMINI_API_KEY` if it is already set on the server.
2. Upload the assignment brief or rubric and select **Extract Assignment Requirements**.
3. Review the checklist. Edit titles, descriptions, categories, or marks, then continue.
4. Upload the student submission and select **Analyze & Grade Assignment**.
5. Review the score, filter results by status, expand a criterion for evidence, and print the report if needed.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Tests mock Gemini so they run offline.

## License

MIT. See [LICENSE](LICENSE).
