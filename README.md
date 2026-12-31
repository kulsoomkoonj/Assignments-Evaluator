# Gradely AI

[![CI](https://github.com/kulsoomkoonj/Assignments-Evaluator/actions/workflows/ci.yml/badge.svg)](https://github.com/kulsoomkoonj/Assignments-Evaluator/actions/workflows/ci.yml) ![License: MIT](https://img.shields.io/badge/License-MIT-1F2937?style=flat-square)


Gradely AI extracts a grading rubric from an assignment brief, turns it into an editable checklist, and scores a student submission against that checklist. Each criterion is marked fulfilled, partially fulfilled, or missing, with marks, feedback, and supporting quotes from the work.

**Live demo:** [https://assignments-evaluator.vercel.app](https://assignments-evaluator.vercel.app)

## Features

- Ingests `.pdf`, `.docx`, `.pptx`, `.xlsx`, and `.txt` files for both rubrics and submissions
- Extracts structured checklist items (title, description, category, max marks) with the Gemini API
- Lets you add, edit, or remove criteria before grading
- Grades each requirement and returns a score, letter grade, evidence quotes, and improvement notes
- Prints or exports the evaluation as a PDF from the browser
- Bring-your-own Gemini API key by default, so a public demo cannot spend a shared server key without limits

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

The browser UI is served by FastAPI. Uploaded files are parsed locally, then the extracted text is sent to Gemini. Temporary files are deleted after each request. Callers should send their own Gemini API key in the `x-api-key` header. A server-side `GEMINI_API_KEY` is used only when `ALLOW_SERVER_API_KEY` is explicitly enabled.

## API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Serves the Gradely AI web interface |
| `GET` | `/api/config` | Reports whether a limited shared server key is available |
| `POST` | `/api/extract-requirements` | Uploads a rubric or brief and returns a JSON checklist |
| `POST` | `/api/grade-assignment` | Uploads a submission plus checklist JSON and returns grades |

`POST` endpoints accept an optional `x-api-key` header. If the caller sends a key, that key is used and the shared-demo quotas do not apply. If the header is omitted:

- The request is rejected with **401** when no usable key is available.
- The request is rejected with **403** when a server key exists but `ALLOW_SERVER_API_KEY` is off.
- Anonymous use of the server key is allowed only when `ALLOW_SERVER_API_KEY=true`, and then only within the per-minute rate limit, per-client daily quota, and global daily cap. Those limits return **429**.

Uploads must use a supported document type. Files larger than the configured size limit are rejected with HTTP 413.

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
ALLOW_SERVER_API_KEY=false
SERVER_KEY_RATE_LIMIT_PER_MINUTE=5
SERVER_KEY_DAILY_QUOTA_PER_CLIENT=10
SERVER_KEY_GLOBAL_DAILY_CAP=50
ALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000,https://assignments-evaluator.vercel.app
MAX_UPLOAD_MB=10
```

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | No, if the key is entered in the UI | unset | Server-side Gemini API key. Unused unless fallback is enabled |
| `ALLOW_SERVER_API_KEY` | No | `false` | Opt-in switch that lets anonymous callers use `GEMINI_API_KEY` |
| `SERVER_KEY_RATE_LIMIT_PER_MINUTE` | No | `5` | Per-client request cap per minute when the shared key is used |
| `SERVER_KEY_DAILY_QUOTA_PER_CLIENT` | No | `10` | Per-client daily request quota when the shared key is used |
| `SERVER_KEY_GLOBAL_DAILY_CAP` | No | `50` | Process-wide daily request cap when the shared key is used |
| `ALLOWED_ORIGINS` | No | Local dev origins and the Vercel demo | Comma-separated CORS allowlist |
| `MAX_UPLOAD_MB` | No | `10` | Maximum upload size in megabytes |

You can also paste a Gemini API key in the header of the web UI. That key stays in browser `localStorage` and is sent to the backend only for the current request.

Leave `ALLOW_SERVER_API_KEY` unset or `false` on a public deployment. Enable it only for a short, operator-controlled demo, and keep the quotas small. Shared-key counters are stored in process memory, so they reset when the server restarts and are not shared across serverless instances. The default-off switch is the primary cost control.

### Run

```bash
python main.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

A sample rubric is included at [`sample_rubric.txt`](sample_rubric.txt) for a first extraction run.

## How to use

1. Paste your own Gemini API key in the header. A shared server key is used only if the operator enabled the limited demo.
2. Upload the assignment brief or rubric and select **Extract Assignment Requirements**.
3. Review the checklist. Edit titles, descriptions, categories, or marks, then continue.
4. Upload the student submission and select **Analyze & Grade Assignment**.
5. Review the score, filter results by status, expand a criterion for evidence, and print the report if needed.

If a request is rejected, the page shows the 401, 403, or 429 message instead of a generic failure.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Tests mock Gemini so they run offline. Security tests cover the default-off fallback, rate limits, daily quotas, and bring-your-own-key requests.

## License

MIT. See [LICENSE](LICENSE).
