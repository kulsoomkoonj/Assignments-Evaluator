import os
import tempfile
import json
import threading
import time
from datetime import datetime, timezone
from typing import Optional
import httpx
from fastapi import FastAPI, UploadFile, File, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# Document parsers
from pypdf import PdfReader
import docx
from pptx import Presentation
import openpyxl

DEFAULT_ALLOWED_ORIGINS = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://assignments-evaluator.vercel.app",
]
DEFAULT_MAX_UPLOAD_MB = 10
UPLOAD_CHUNK_SIZE = 1024 * 1024
ALLOWED_UPLOAD_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".doc",
    ".pptx",
    ".ppt",
    ".xlsx",
    ".xls",
    ".txt",
    ".md",
}

# Shared server-key demo limits. These apply only when ALLOW_SERVER_API_KEY is on
# and the caller did not send their own Gemini key.
DEFAULT_SERVER_KEY_RATE_LIMIT_PER_MINUTE = 5
DEFAULT_SERVER_KEY_DAILY_QUOTA_PER_CLIENT = 10
DEFAULT_SERVER_KEY_GLOBAL_DAILY_CAP = 50


def get_allowed_origins() -> list[str]:
    """Return CORS origins from ALLOWED_ORIGINS, falling back to safe defaults.

    A wildcard origin is rejected because it cannot be combined with credentialed
    requests and would otherwise expose the API to any site.
    """
    configured = os.environ.get("ALLOWED_ORIGINS", "").strip()
    if not configured:
        return list(DEFAULT_ALLOWED_ORIGINS)

    origins: list[str] = []
    for origin in configured.split(","):
        cleaned = origin.strip().rstrip("/")
        if not cleaned or cleaned == "*":
            continue
        origins.append(cleaned)

    return origins or list(DEFAULT_ALLOWED_ORIGINS)


def get_max_upload_bytes() -> int:
    raw_mb = os.environ.get("MAX_UPLOAD_MB", str(DEFAULT_MAX_UPLOAD_MB)).strip()
    try:
        max_mb = float(raw_mb)
    except ValueError:
        max_mb = float(DEFAULT_MAX_UPLOAD_MB)
    if max_mb <= 0:
        max_mb = float(DEFAULT_MAX_UPLOAD_MB)
    return int(max_mb * 1024 * 1024)


def env_flag_enabled(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def is_server_key_fallback_enabled() -> bool:
    """Server-key fallback is opt-in so a public demo cannot spend the owner key by default."""
    return env_flag_enabled("ALLOW_SERVER_API_KEY", default=False)


def get_positive_int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def get_server_key_rate_limit_per_minute() -> int:
    return get_positive_int_env(
        "SERVER_KEY_RATE_LIMIT_PER_MINUTE",
        DEFAULT_SERVER_KEY_RATE_LIMIT_PER_MINUTE,
    )


def get_server_key_daily_quota_per_client() -> int:
    return get_positive_int_env(
        "SERVER_KEY_DAILY_QUOTA_PER_CLIENT",
        DEFAULT_SERVER_KEY_DAILY_QUOTA_PER_CLIENT,
    )


def get_server_key_global_daily_cap() -> int:
    return get_positive_int_env(
        "SERVER_KEY_GLOBAL_DAILY_CAP",
        DEFAULT_SERVER_KEY_GLOBAL_DAILY_CAP,
    )


def normalize_api_key(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def get_client_id(request: Request) -> str:
    """Identify an anonymous caller by IP. Prefer proxy headers used by Vercel."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        candidate = forwarded.split(",")[0].strip()
        if candidate:
            return candidate

    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip

    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def validate_upload_type(filename: Optional[str]) -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_UPLOAD_EXTENSIONS))
        shown = ext or "unknown"
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{shown}'. Please upload one of: {allowed}.",
        )
    return ext


class ServerKeyGuard:
    """In-memory rate limit and daily quotas for anonymous server-key usage."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._minute_hits: dict[str, list[float]] = {}
        self._client_daily: dict[str, tuple[str, int]] = {}
        self._global_day = ""
        self._global_count = 0

    def reset(self) -> None:
        with self._lock:
            self._minute_hits.clear()
            self._client_daily.clear()
            self._global_day = ""
            self._global_count = 0

    def consume(self, client_id: str) -> None:
        now = time.time()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        rate_limit = get_server_key_rate_limit_per_minute()
        daily_quota = get_server_key_daily_quota_per_client()
        global_cap = get_server_key_global_daily_cap()

        with self._lock:
            if self._global_day != today:
                self._global_day = today
                self._global_count = 0
                self._client_daily.clear()
                self._minute_hits.clear()

            if self._global_count >= global_cap:
                raise HTTPException(
                    status_code=429,
                    detail=(
                        "The shared demo has reached its daily request cap. "
                        "Paste your own Gemini API key to continue."
                    ),
                    headers={"Retry-After": "3600"},
                )

            day, count = self._client_daily.get(client_id, (today, 0))
            if day != today:
                count = 0
            if count >= daily_quota:
                raise HTTPException(
                    status_code=429,
                    detail=(
                        "Daily usage quota for the shared server key has been reached. "
                        "Paste your own Gemini API key to continue."
                    ),
                    headers={"Retry-After": "3600"},
                )

            window_start = now - 60
            hits = [stamp for stamp in self._minute_hits.get(client_id, []) if stamp > window_start]
            if len(hits) >= rate_limit:
                retry_after = max(1, int(60 - (now - hits[0])) + 1)
                raise HTTPException(
                    status_code=429,
                    detail=(
                        "Too many requests using the shared server key. "
                        "Please wait a minute, or paste your own Gemini API key."
                    ),
                    headers={"Retry-After": str(retry_after)},
                )

            hits.append(now)
            self._minute_hits[client_id] = hits
            self._client_daily[client_id] = (today, count + 1)
            self._global_count += 1


server_key_guard = ServerKeyGuard()


def resolve_request_api_key(request: Request, x_api_key: Optional[str]) -> str:
    """Use a caller-supplied key when present; otherwise apply the opt-in server fallback."""
    client_key = normalize_api_key(x_api_key)
    if client_key:
        return client_key

    server_key = get_default_api_key()
    if not is_server_key_fallback_enabled():
        if server_key:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Shared server API key usage is disabled. "
                    "Paste your own Gemini API key in the header to continue."
                ),
            )
        raise HTTPException(
            status_code=401,
            detail=(
                "Gemini API key is required. "
                "Paste your own Gemini API key in the header to continue."
            ),
        )

    if not server_key:
        raise HTTPException(
            status_code=401,
            detail=(
                "Gemini API key is missing. "
                "Paste your own Gemini API key in the header to continue."
            ),
        )

    server_key_guard.consume(get_client_id(request))
    return server_key


def parse_model_json(response_text: str, error_detail: str) -> dict:
    """Parse Gemini JSON, including responses wrapped in markdown fences."""
    try:
        parsed = json.loads(response_text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    clean_text = response_text.replace("```json", "").replace("```", "").strip()
    try:
        parsed = json.loads(clean_text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    raise HTTPException(status_code=500, detail=error_detail)


async def save_limited_upload(file: UploadFile) -> str:
    """Persist an upload to a temp file, rejecting payloads over the size limit."""
    max_bytes = get_max_upload_bytes()
    filename = file.filename or "upload"
    suffix = os.path.splitext(filename)[1]

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            limit_mb = max_bytes / (1024 * 1024)
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds the {limit_mb:.0f} MB size limit.",
            )
        chunks.append(chunk)

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        for chunk in chunks:
            temp_file.write(chunk)
        return temp_file.name


app = FastAPI(title="AI Assignment Checker & Compliance Evaluator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "x-api-key", "Authorization"],
)

def extract_text_from_pdf(file_path: str) -> str:
    try:
        reader = PdfReader(file_path)
        text = ""
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        return text.strip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse PDF file: {str(e)}")

def extract_text_from_docx(file_path: str) -> str:
    try:
        doc = docx.Document(file_path)
        text = []
        for paragraph in doc.paragraphs:
            if paragraph.text:
                text.append(paragraph.text)
        
        # Extract table content
        for table in doc.tables:
            for row in table.rows:
                row_text = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_text:
                    text.append(" | ".join(row_text))
                    
        return "\n".join(text).strip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse DOCX file: {str(e)}")

def extract_text_from_pptx(file_path: str) -> str:
    try:
        prs = Presentation(file_path)
        text = []
        for idx, slide in enumerate(prs.slides):
            text.append(f"\n--- Slide {idx + 1} ---")
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text:
                    text.append(shape.text)
        return "\n".join(text).strip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse PPTX file: {str(e)}")

def extract_text_from_xlsx(file_path: str) -> str:
    try:
        wb = openpyxl.load_workbook(file_path, data_only=True)
        text = []
        for name in wb.sheetnames:
            sheet = wb[name]
            text.append(f"\n--- Sheet: {name} ---")
            for row in sheet.iter_rows(values_only=True):
                if any(row):  # If row is not entirely empty
                    row_str = " | ".join([str(val) if val is not None else "" for val in row])
                    text.append(row_str)
        return "\n".join(text).strip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse XLSX file: {str(e)}")

def extract_text(file_path: str, filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    if ext == '.pdf':
        return extract_text_from_pdf(file_path)
    elif ext in ['.docx', '.doc']:
        return extract_text_from_docx(file_path)
    elif ext in ['.pptx', '.ppt']:
        return extract_text_from_pptx(file_path)
    elif ext in ['.xlsx', '.xls']:
        return extract_text_from_xlsx(file_path)
    elif ext in ['.txt', '.md']:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()
    else:
        raise HTTPException(
            status_code=400, 
            detail=f"Unsupported file format '{ext}'. Please upload PDF, DOCX, PPTX, XLSX, or TXT."
        )

def get_default_api_key() -> Optional[str]:
    # Check OS env variable
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        return key
    
    # Check local .env file
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip().startswith("GEMINI_API_KEY="):
                        parts = line.strip().split("=", 1)
                        if len(parts) == 2:
                            val = parts[1].strip().strip('"').strip("'")
                            if val:
                                return val
        except Exception:
            pass
    return None

async def query_gemini_api(prompt: str, api_key: str) -> str:
    import asyncio
    if not api_key:
        raise HTTPException(status_code=401, detail="Gemini API Key is missing. Please configure it in .env or enter it in the UI.")
    
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json"
        }
    }
    
    max_retries = 3
    retry_delay = 2.0  # seconds
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        for attempt in range(max_retries):
            try:
                response = await client.post(url, headers=headers, json=payload)
                
                # Handle rate limit (429) or high demand (503) with retries
                if response.status_code in [429, 503] and attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2
                    continue
                    
                if response.status_code != 200:
                    error_msg = f"Gemini API error (Status {response.status_code}): {response.text}"
                    try:
                        err_json = response.json()
                        error_msg = err_json.get("error", {}).get("message", error_msg)
                    except Exception:
                        pass
                    raise HTTPException(status_code=response.status_code, detail=error_msg)
                
                res_json = response.json()
                text = res_json['candidates'][0]['content']['parts'][0]['text']
                return text
            except httpx.RequestError as exc:
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2
                    continue
                raise HTTPException(status_code=500, detail=f"HTTP request to Gemini API failed: {str(exc)}")

@app.post("/api/extract-requirements")
async def api_extract_requirements(
    request: Request,
    file: UploadFile = File(...),
    x_api_key: Optional[str] = Header(None, alias="x-api-key")
):
    api_key = resolve_request_api_key(request, x_api_key)
    validate_upload_type(file.filename)

    temp_path = await save_limited_upload(file)

    try:
        extracted_text = extract_text(temp_path, file.filename or "")
        if not extracted_text.strip():
            raise HTTPException(status_code=400, detail="The uploaded file appears to be empty or contains no readable text.")
            
        prompt = f"""
Analyze the following text extracted from a syllabus, grading rubric, or assignment guidelines document.
Your goal is to extract the core requirements that a student must fulfill for their assignment.

CRITICAL SPEED & CONCISENESS INSTRUCTIONS:
1. Extract ONLY the most important criteria (maximum 8-10 core requirements).
2. Keep the 'requirement' title very short (2-4 words).
3. Keep the 'description' extremely brief (maximum 10-15 words). Do not write long paragraphs.
4. Distribute max_marks proportionally (total sum must be 100).

Return the result STRICTLY as a JSON object matching this schema. Do not write markdown wrapper.
JSON Schema:
{{
  "checklist": [
    {{
      "id": 1,
      "requirement": "Requirement title",
      "description": "Brief description (max 15 words)",
      "category": "Content" | "Formatting" | "Technical" | "Structure" | "References" | "Other",
      "max_marks": 10
    }}
  ]
}}

Extracted Guideline Text:
---
{extracted_text}
---
"""
        response_text = await query_gemini_api(prompt, api_key)
        return parse_model_json(
            response_text,
            "Failed to parse checklist response from Gemini API. The AI output was not valid JSON.",
        )

    finally:
        os.unlink(temp_path)

@app.post("/api/grade-assignment")
async def api_grade_assignment(
    request: Request,
    file: UploadFile = File(...),
    requirements: str = File(...), # JSON stringified list of requirements
    x_api_key: Optional[str] = Header(None, alias="x-api-key")
):
    api_key = resolve_request_api_key(request, x_api_key)
    validate_upload_type(file.filename)

    try:
        req_list = json.loads(requirements)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid requirements JSON format.")

    temp_path = await save_limited_upload(file)

    try:
        assignment_text = extract_text(temp_path, file.filename or "")
        if not assignment_text.strip():
            raise HTTPException(status_code=400, detail="The student assignment file appears to be empty or contains no readable text.")
            
        prompt = f"""
You are an expert academic evaluator and grader. You must grade the student's assignment with EXTREME STRICTNESS.
Do not give the student the benefit of the doubt. If a requirement is not covered comprehensively with depth and high quality, do not mark it as 'fulfilled'.

Your tasks:
1. For each requirement, determine the compliance status strictly:
   - 'fulfilled': the requirement is 100% met, fully addressed, and clear in the text.
   - 'partially_fulfilled': some parts are mentioned, but it lacks depth, has clear omissions, or is weak.
   - 'missing': the requirement is absent, not addressed, or not supported by any textual evidence.
2. Award a score (`marks_obtained`) out of `max_marks`. Be extremely strict:
   - 'fulfilled': get 85% to 100% of max_marks (only for flawless content).
   - 'partially_fulfilled': get 10% to 50% of max_marks (due to incomplete or weak work).
   - 'missing': must get 0 marks.
3. Provide a clear, constructive feedback explanation (`feedback`) for why this score was awarded. Indicate exactly what is missing or weak.
4. Extract the exact text or sentence from the student's submission that serves as evidence (`evidence`) for your grading. If the status is 'missing', set evidence to "".
5. Provide overall feedback summarizing the work, key strengths, and an overall letter grade (A+, A, B, C, F, etc.) based on the total percentage.
6. List actionable suggestions for improvement.

Return the result STRICTLY as a JSON object matching this schema. Do not write markdown wrapping.
JSON Schema:
{{
  "overall_score": 85.0,
  "total_possible_score": 100.0,
  "grade": "A-",
  "overall_feedback": "A summary of the assignment performance...",
  "suggestions": [
    "Add more detailed figures in Section 2",
    "Include a formal bibliography"
  ],
  "results": [
    {{
      "id": 1,
      "requirement": "Requirement title",
      "status": "fulfilled" | "partially_fulfilled" | "missing",
      "marks_obtained": 9.5,
      "max_marks": 10.0,
      "feedback": "Why this score was given.",
      "evidence": "Exact quote or reference from student text"
    }}
  ]
}}

Requirements Checklist:
---
{json.dumps(req_list, indent=2)}
---

Student's Assignment Submission:
---
{assignment_text}
---
"""
        response_text = await query_gemini_api(prompt, api_key)
        return parse_model_json(
            response_text,
            "Failed to parse grading response from Gemini API. The AI output was not valid JSON.",
        )

    finally:
        os.unlink(temp_path)

# Serve Frontend static files
@app.get("/")
async def read_index():
    return FileResponse("static/index.html")

@app.get("/api/config")
async def api_config():
    fallback_enabled = is_server_key_fallback_enabled()
    fallback_available = fallback_enabled and get_default_api_key() is not None
    return {
        "has_api_key": fallback_available,
        "server_key_fallback_enabled": fallback_enabled,
        "requires_client_key": not fallback_available,
    }

# Mount directory static/ for style.css, app.js
app.mount("/static", StaticFiles(directory="static"), name="static")

if __name__ == "__main__":
    import uvicorn
    # Create static directory if not exists
    os.makedirs("static", exist_ok=True)
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
