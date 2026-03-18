# ATS Resume Tailoring Agent — LaTeX Workflow

AI agent that directly edits your LaTeX resume to optimize it for specific job descriptions. Uses LangGraph with iterative ATS scoring.

## Flow

```
parse_latex + analyze_job → edit_latex (Skills/Experience/Projects) → verify_ats → loop if needed → compile PDF
                                                                                                  → cover letter
```

**Protected sections (never modified):** Education, Personal Info, Achievements  
**Modified sections:** Skills, Experience bullets, Projects

## Setup

```bash
pip install -r requirements.txt

# Install MiKTeX for PDF compilation: https://miktex.org/download
# (falls back to online compiler if pdflatex not available)
```

Set your API key in `.env`:
```
GEMINI_API_KEY=your_key_here
```

## Input Files

Place in `input/`:
- `resume.tex` — Your LaTeX resume source
- `job.txt` — Target job description

## Usage

```bash
python main.py --mode all             # Resume + cover letter
python main.py --mode resume          # Resume only
python main.py --mode cover-letter    # Cover letter only
python main.py --latex input/my.tex --job input/jd.txt
```

## Output

Files saved to `output/`:
- `<Name>_<Company>_<timestamp>.tex` + `.pdf` — Tailored resume
- `cover_letter.txt` — Cover letter
