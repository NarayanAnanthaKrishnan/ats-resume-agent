"""
FastAPI backend for the Resume ATS Tailoring Agent.
Wraps the LangGraph workflow and serves generated files.
"""
import os
import json
import shutil
import subprocess
import tempfile
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Resume ATS Tailoring API", version="1.0.0")

# CORS for Next.js dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


@app.post("/api/generate")
async def generate(
    resume: UploadFile = File(...),
    job_description: str = Form(...),
    mode: str = Form(default="all"),
):
    """
    Run the resume tailoring workflow.
    
    - resume: PDF file upload
    - job_description: Job description text
    - mode: "all" | "resume" | "cover-letter"
    """
    if mode not in ("all", "resume", "cover-letter"):
        raise HTTPException(status_code=400, detail="Mode must be 'all', 'resume', or 'cover-letter'")

    # Validate API keys
    if not os.environ.get("GEMINI_API_KEY"):
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY not configured on server")
    if not os.environ.get("TAVILY_API_KEY") and mode != "cover-letter":
        raise HTTPException(status_code=500, detail="TAVILY_API_KEY not configured on server")

    # Save uploaded file to temp location
    tmp_dir = tempfile.mkdtemp()
    tmp_resume_path = os.path.join(tmp_dir, resume.filename or "resume.pdf")
    try:
        with open(tmp_resume_path, "wb") as f:
            content = await resume.read()
            f.write(content)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to save uploaded file: {e}")

    try:
        # Import and run the workflow
        from main import run_workflow
        result = run_workflow(
            resume_path=tmp_resume_path,
            job_text=job_description,
            mode=mode
        )

        # Build response with download URLs
        downloadable_files = []
        for f_info in result.get("files", []):
            downloadable_files.append({
                "name": f_info["name"],
                "type": f_info["type"],
                "url": f"/api/download/{f_info['name']}"
            })

        return {
            "success": True,
            "candidate_name": result.get("candidate_name"),
            "initial_score": result.get("initial_score"),
            "final_score": result.get("final_score"),
            "iterations": result.get("iterations"),
            "cover_letter_text": result.get("cover_letter_text"),
            "tailored_resume": result.get("tailored_resume"),
            "files": downloadable_files,
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        # Clean up temp file
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.get("/api/download/{filename}")
async def download_file(filename: str):
    """Serve a generated file from the output directory."""
    # Sanitize filename to prevent directory traversal
    safe_name = os.path.basename(filename)
    file_path = os.path.join(OUTPUT_DIR, safe_name)

    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(
        path=file_path,
        filename=safe_name,
        media_type="application/octet-stream"
    )


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "gemini_key": bool(os.environ.get("GEMINI_API_KEY")),
        "tavily_key": bool(os.environ.get("TAVILY_API_KEY")),
    }


@app.post("/api/regenerate")
async def regenerate(request: Request):
    """
    Regenerate a resume PDF from edited JSON data.
    Accepts the full TailoredResume JSON, saves it, and re-runs the MCP PDF generator.
    """
    try:
        resume_data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Save the edited JSON
    json_path = os.path.join(OUTPUT_DIR, "tailored_resume.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(resume_data, f, indent=2)

    # Remove old PDFs so we can detect the new one
    for fname in os.listdir(OUTPUT_DIR):
        if fname.startswith("Tailored-Resume") and fname.endswith(".pdf"):
            os.remove(os.path.join(OUTPUT_DIR, fname))

    # Run MCP to regenerate PDF
    mcp_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resume-generator-mcp")
    client_script = os.path.join(mcp_dir, "test-client.js")

    try:
        subprocess.run(["node", client_script], cwd=mcp_dir, check=True, capture_output=True, timeout=30)
    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=500, detail=f"MCP PDF generation failed: {e}")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=500, detail="MCP PDF generation timed out")

    # Find the generated PDF
    pdf_name = None
    for fname in os.listdir(OUTPUT_DIR):
        if fname.startswith("Tailored-Resume") and fname.endswith(".pdf"):
            pdf_name = fname
            break

    if not pdf_name:
        raise HTTPException(status_code=500, detail="PDF was not generated")

    return {
        "success": True,
        "pdf_url": f"/api/download/{pdf_name}",
        "pdf_name": pdf_name,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
