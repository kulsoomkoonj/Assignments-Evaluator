import os
import shutil
import tempfile
import json
from typing import List, Optional
import httpx
from fastapi import FastAPI, UploadFile, File, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# Document parsers
from pypdf import PdfReader
import docx
from pptx import Presentation
import openpyxl

app = FastAPI(title="AI Assignment Checker & Compliance Evaluator")

# Enable CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
    file: UploadFile = File(...),
    x_api_key: Optional[str] = Header(None, alias="x-api-key")
):
    api_key = x_api_key or get_default_api_key()
    if not api_key:
        raise HTTPException(status_code=400, detail="Gemini API Key is missing. Please configure it in .env or enter it in the UI.")
        
    with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as temp_file:
        shutil.copyfileobj(file.file, temp_file)
        temp_path = temp_file.name
        
    try:
        extracted_text = extract_text(temp_path, file.filename)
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
        
        # Parse output to ensure valid JSON
        try:
            checklist_data = json.loads(response_text)
            return checklist_data
        except json.JSONDecodeError:
            # Fallback cleanup of potential markdown backticks
            clean_text = response_text.replace("```json", "").replace("```", "").strip()
            try:
                checklist_data = json.loads(clean_text)
                return checklist_data
            except Exception:
                raise HTTPException(status_code=500, detail="Failed to parse checklist response from Gemini API. The AI output was not valid JSON.")
                
    finally:
        os.unlink(temp_path)

@app.post("/api/grade-assignment")
async def api_grade_assignment(
    file: UploadFile = File(...),
    requirements: str = File(...), # JSON stringified list of requirements
    x_api_key: Optional[str] = Header(None, alias="x-api-key")
):
    api_key = x_api_key or get_default_api_key()
    if not api_key:
        raise HTTPException(status_code=400, detail="Gemini API Key is missing. Please configure it in .env or enter it in the UI.")
        
    try:
        req_list = json.loads(requirements)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid requirements JSON format.")
        
    with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as temp_file:
        shutil.copyfileobj(file.file, temp_file)
        temp_path = temp_file.name
        
    try:
        assignment_text = extract_text(temp_path, file.filename)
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
        
        try:
            grading_data = json.loads(response_text)
            return grading_data
        except json.JSONDecodeError:
            clean_text = response_text.replace("```json", "").replace("```", "").strip()
            try:
                grading_data = json.loads(clean_text)
                return grading_data
            except Exception:
                raise HTTPException(status_code=500, detail="Failed to parse grading response from Gemini API. The AI output was not valid JSON.")
                
    finally:
        os.unlink(temp_path)

# Serve Frontend static files
@app.get("/")
async def read_index():
    return FileResponse("static/index.html")

@app.get("/api/config")
async def api_config():
    return {"has_api_key": get_default_api_key() is not None}

# Mount directory static/ for style.css, app.js
app.mount("/static", StaticFiles(directory="static"), name="static")

if __name__ == "__main__":
    import uvicorn
    # Create static directory if not exists
    os.makedirs("static", exist_ok=True)
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
