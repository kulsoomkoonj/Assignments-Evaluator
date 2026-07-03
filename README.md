# Gradely AI: Assignment Compliance & Grading Checker

An AI-powered tool that automatically extracts grading rubrics and guidelines from files, builds an interactive requirement checklist, and grades student assignments against it. It highlights missing elements, calculates grades, and provides detailed feedback.

## Features

- **Document Ingestion**: Supports `.pdf`, `.docx`, `.pptx`, `.xlsx`, and `.txt` files for both requirement sheets and student submissions.
- **Rubric Extraction**: Automatically identifies and pulls structured checklist items (weight, categories, description, requirements) using the Gemini API.
- **Interactive Rubric Checklist**: Add, edit, or delete criteria before running evaluations.
- **Granular Evaluation**: Checks student assignments item-by-item to mark them as *Fulfilled*, *Partially Fulfilled*, or *Missing*, complete with marks allocation and specific text quotes supporting the evaluation.
- **Aesthetic Dashboard**: Custom glassmorphic dark interface with circular progress rings, responsive metrics, visual status boards, and full filter tabs.
- **Printable Reports**: Integrated stylesheet support to print or export results as clean PDFs.

---

## Installation & Setup

Ensure you have **Python 3.10+** installed.

### 1. Clone or Extract the Workspace
Open your terminal in the `Assignment cheacker` directory.

### 2. Install Dependencies
Install all required Python libraries via `pip`:

```bash
pip install -r requirements.txt
```

*Note: The libraries installed are `fastapi`, `uvicorn`, `python-multipart` for the web server, and `pypdf`, `python-docx`, `python-pptx`, `openpyxl` for file text extraction.*

---

## Running the Application

To run the local server, execute the following command in your terminal:

```bash
python main.py
```

You should see output indicating the server is running:
`INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)`

### Open in Browser
Visit the following URL in your web browser:
👉 **[http://127.0.0.1:8000](http://127.0.0.1:8000)**

---

## How to Use the Tool

1. **Enter Gemini API Key**: Paste your Gemini API Key in the top header. Your key is stored in your local browser storage (`localStorage`) and is sent directly to Google's Gemini server via the backend. It is never stored on a third-party server.
2. **Step 1: Upload Requirements File**: Upload the assignment instruction file or rubric (e.g. `Assignment_Instructions.pdf`). Click **Extract Assignment Requirements**.
3. **Step 2: Review and Edit Checklist**: Review the generated requirements. You can:
   - Click the edit icon to adjust titles, descriptions, categories, or max marks.
   - Click the delete icon to remove irrelevant criteria.
   - Click **Add Item** to insert any requirement the AI might have missed.
   - Once ready, click **Proceed to Assignment Upload**.
4. **Step 3: Upload Student Assignment**: Upload the student's submission file (e.g. `Student_Submission.docx`). Click **Analyze & Grade Assignment**.
5. **Step 4: View Dashboard**:
   - See the overall score percentage, letter grade, and compliance statistics.
   - Read the overall constructive critique.
   - Use the **Filter Tabs** to narrow down requirements by their status (e.g., look only at *Missing* components).
   - Click on any checklist card to expand it and review detailed feedback and the exact evidence quote from the student's submission.
   - Click **Print & Export PDF Report** to print or save the detailed evaluation.
