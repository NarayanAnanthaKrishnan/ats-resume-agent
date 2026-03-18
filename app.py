"""
Thin FastAPI wrapper around the resume agent.
Does NOT modify main.py — just imports and calls run_workflow().
"""

import os
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
import uvicorn

app = FastAPI(title="ATS Resume Tailoring Agent")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LATEX_PATH = os.path.join(BASE_DIR, "input", "resume.tex")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
WEB_DIR = os.path.join(BASE_DIR, "web")


class GenerateRequest(BaseModel):
    job_description: str
    mode: str = "all"


# ── Pages ──────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def index():
    html_path = os.path.join(WEB_DIR, "index.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return f.read()


# ── API ────────────────────────────────────────────────

@app.post("/api/generate")
def generate(req: GenerateRequest):
    """Run the resume tailoring pipeline. Blocking — takes 1-3 min."""
    if not os.path.isfile(LATEX_PATH):
        raise HTTPException(400, "input/resume.tex not found. Place your LaTeX resume there.")

    # Import here to avoid slow startup from langchain imports
    from main import run_workflow

    try:
        result = run_workflow(
            latex_path=LATEX_PATH,
            job_text=req.job_description.strip(),
            mode=req.mode
        )
    except Exception as e:
        raise HTTPException(500, f"Pipeline error: {e}")

    return {
        "ats_score": result.get("ats_score"),
        "ats_match": result.get("ats_match", {}),
        "iterations": result.get("iterations", 0),
        "candidate_name": result.get("candidate_name", ""),
        "cover_letter_text": result.get("cover_letter_text", ""),
        "files": [
            {"name": f["name"], "type": f["type"]}
            for f in result.get("files", [])
        ]
    }


@app.get("/api/files/{filename}")
def download_file(filename: str):
    """Serve a generated file from output/."""
    safe_name = os.path.basename(filename)
    filepath = os.path.join(OUTPUT_DIR, safe_name)
    if not os.path.isfile(filepath):
        raise HTTPException(404, "File not found")
    return FileResponse(filepath, filename=safe_name)


@app.get("/api/preview/{filename}")
def preview_pdf(filename: str):
    """Serve a PDF for in-browser preview."""
    safe_name = os.path.basename(filename)
    if not safe_name.endswith(".pdf"):
        raise HTTPException(400, "Only PDF preview supported")
    filepath = os.path.join(OUTPUT_DIR, safe_name)
    if not os.path.isfile(filepath):
        raise HTTPException(404, "File not found")
    return FileResponse(filepath, media_type="application/pdf")


# ── Run ────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, timeout_keep_alive=600)
