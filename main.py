import os
import sys
import json
import argparse
import subprocess
import requests
import pypdf
from typing import List, Optional, TypedDict
from datetime import datetime

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, START, END


# ==========================================
# 1. Pydantic Models
# ==========================================

class JobAnalysis(BaseModel):
    """Structured requirements extracted from a job description."""
    role_title: Optional[str] = Field(description="The job title", default=None)
    company: Optional[str] = Field(description="The hiring company name", default=None)
    must_have_skills: List[str] = Field(description="List of explicitly required skills", default_factory=list)
    nice_to_have_skills: List[str] = Field(description="List of preferred or bonus skills", default_factory=list)
    key_responsibilities: List[str] = Field(description="Top 5 key responsibilities of the role", default_factory=list)
    important_keywords: List[str] = Field(description="Important keywords, acronyms and technologies mentioned", default_factory=list)


class ATSVerification(BaseModel):
    """ATS verification result for a tailored resume."""
    score: float = Field(description="ATS match score out of 100", ge=0, le=100)
    matched_skills: List[str] = Field(description="JD skills found in the resume", default_factory=list)
    missing_skills: List[str] = Field(description="JD skills still missing from the resume", default_factory=list)
    feedback: List[str] = Field(description="Specific actionable suggestions for improvement", default_factory=list)
    sections_verified: List[str] = Field(description="List of sections that were checked", default_factory=list)
    is_acceptable: bool = Field(description="True if the resume is ATS-ready (score >= 75), False if more optimization needed", default=False)


class CoverLetter(BaseModel):
    """A professionally structured cover letter."""
    recipient_name: Optional[str] = Field(default="Hiring Manager")
    company_name: Optional[str] = Field(default=None)
    role_title: Optional[str] = Field(default=None)
    opening_paragraph: str = Field(description="Hook paragraph with company-specific enthusiasm and strongest qualification")
    body_paragraph: str = Field(description="2-3 key achievements mapped to JD requirements with metrics")
    closing_paragraph: str = Field(description="Call-to-action with unique value proposition")


# ==========================================
# 2. Prompts
# ==========================================

JOB_ANALYZER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an expert technical recruiter. Analyze this job description and extract structured requirements.

INSTRUCTIONS:
- Identify the role title and company name.
- Separate MUST-HAVE skills from NICE-TO-HAVE skills strictly.
- Extract top 5 key responsibilities.
- Identify ALL important keywords: technical terms, tools, acronyms (with full forms), soft skills, industry terms.
- Only extract what is present or strongly implied. Do NOT hallucinate."""),
    ("human", "Job Description:\n\n{job_text}")
])

EDIT_LATEX_PROMPT = ChatPromptTemplate.from_messages([
    ("system", r"""You are an expert ATS resume optimizer who works DIRECTLY with LaTeX source code. You will receive:
1. A complete LaTeX resume
2. A structured job analysis

YOUR TASK: Modify ONLY the Skills, Experience, and Projects sections to maximize ATS compatibility for the target role.

═══════════════════════════════════════════
PROTECTED SECTIONS — DO NOT MODIFY AT ALL:
═══════════════════════════════════════════
- The ENTIRE preamble (everything before \begin{{document}})
- Personal info / header (the \begin{{center}}...\end{{center}} block)
- \section{{Education}} — preserve EXACTLY as-is
- \section{{Achievements}} — preserve EXACTLY as-is
- The \end{{document}} line

═══════════════════════════════════════════
SECTIONS YOU MUST OPTIMIZE:
═══════════════════════════════════════════

**\section{{Skills}}:**
- PRIORITIZE adding MUST-HAVE skills from the JD.
- You MAY OMIT nice-to-have or less relevant skills if adding them would make the list too long.
- DO NOT add qualifiers like "Familiar" or "Basic" — just list the skills.
- REORDER skill categories to put the most JD-relevant category first.
- You MAY REMOVE older or least relevant existing skills to make room for JD keywords and keep the section concise.

**\section{{Experience}}:**
- REWRITE bullet points to incorporate JD keywords naturally.
- Follow the pattern: Action Verb + Technology/Tool + Task + Measurable Impact.
- DO NOT change job titles, company names, or dates.
- DO NOT invent new metrics — preserve ALL original numbers exactly.
- DO NOT add new job entries.
- CRITICAL: To keep the resume strictly on ONE PAGE, you MUST edit down, shorten, or completely replace older/less relevant bullet points to make room for new keywords. Do not just pile on words; condense and crop where necessary.

**\section{{Projects}}:**
- REWRITE project descriptions to emphasize technologies and outcomes aligned with the JD.
- DO NOT change project names.
- DO NOT invent features or technologies the projects didn't use.
- You MAY adjust the emphasis to highlight JD-relevant aspects.
- CRITICAL: Condense and shorten descriptions to save space while adding JD keywords.

═══════════════════════════════════════════
ABSOLUTE RULES:
═══════════════════════════════════════════
1. Output must be a COMPLETE, COMPILABLE LaTeX document (start with \documentclass, end with \end{{document}})
2. NEVER break LaTeX syntax — preserve all commands, environments, braces
3. NEVER fabricate experience entries, metrics, or quantified results
4. PRESERVE the exact same number of work entries and project entries
5. Focus heavily on MUST-HAVE skills. It is okay to drop nice-to-have skills to save space.
6. CRITICAL STRICT LENGTH: The resume MUST remain ONE PAGE. Actively shorten descriptions, consolidate bullet points, and crop less relevant details to prevent content spillover. Do NOT make the text longer than the original.

{improvement_feedback}

OUTPUT: Only the complete LaTeX source code. No explanations, no markdown fences."""),
    ("human", """LaTeX Resume:
{latex_source}

Job Analysis:
{job_analysis}""")
])

VERIFY_ATS_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a STRICT ATS keyword-matching system. Score this resume against the job description.

SCORING RUBRIC:
1. Count MUST-HAVE skills in JD. Check each against the resume content. 
2. Count NICE-TO-HAVE skills. Check each against the resume.
3. score = ((matched_must_have / total_must_have) * 70) + ((matched_nice_to_have / total_nice_to_have) * 30)

RULES:
- Only count EXACT matches or very close synonyms (e.g., "JS" = "JavaScript")
- "Python" ≠ "Java". No cross-technology credit.
- Set is_acceptable to True ONLY if score >= 75
- In feedback, list EXACTLY which skills are missing and WHERE they could be naturally added
- Check ONLY the Skills, Experience, and Projects sections (Education and Achievements are protected)
- Be BRUTALLY honest. A weak resume must score low."""),
    ("human", "Resume Content:\n{resume_content}\n\nJob Requirements:\n{job_analysis}")
])

REDUCE_LENGTH_PROMPT = ChatPromptTemplate.from_messages([
    ("system", r"""You are an expert ATS resume optimizer who works DIRECTLY with LaTeX source code.
YOUR CRITICAL TASK: The current resume is {page_count} pages long. It MUST be reduced to exactly 1 page.

You are receiving the CURRENT tailored LaTeX source.

═══════════════════════════════════════════
ABSOLUTE RULES FOR REDUCING LENGTH:
═══════════════════════════════════════════
1. DO NOT touch the Preamble, Personal Info, Education, or Achievements sections.
2. YOU MUST REMOVE lines from the Skills, Experience, or Projects sections.
3. Identify the least important bullet points in Experience or Projects and DELETE THEM entirely.
4. If a bullet point spills over to a second line by just a few words, rephrase it to be shorter.
5. REMOVE nice-to-have skills if the Skills section is too bulky.
6. PRESERVE the MUST-HAVE skills from the JD.
7. Output must be a COMPLETE, COMPILABLE LaTeX document (start with \documentclass, end with \end{{document}}).
8. NEVER break LaTeX syntax.

This is iteration {length_iterations} of trying to fix the length. BE AGGRESSIVE in cutting content.

OUTPUT: Only the complete LaTeX source code. No explanations, no markdown fences."""),
    ("human", """Current Tailored LaTeX:
{latex_source}
""")
])

COVER_LETTER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an expert cover letter writer. Create a compelling, personalized cover letter.

STRUCTURE (3 paragraphs):
1. **Opening (3-4 sentences):** Genuine hook about the company/role, mention role title, preview strongest qualification. NEVER start with "I am writing to apply..."
2. **Body (5-7 sentences):** 2-3 KEY achievements from the resume mapped to JD requirements with EXACT metrics. Connect each to a job responsibility.
3. **Closing (2-3 sentences):** Unique value proposition, enthusiasm, professional call to action.

RULES:
- NEVER fabricate — only use information from the resume
- MATCH the JD tone (startup=casual, enterprise=formal)
- Under 350 words total
- Reference company by name at least twice
- Don't repeat the resume verbatim — add context and narrative"""),
    ("human", """Resume Content:
{resume_content}

Job Requirements:
{job_analysis}

Candidate Name: {candidate_name}
Company: {company_name}
Role: {role_title}""")
])


# ==========================================
# 3. LangGraph State
# ==========================================

class ResumeState(TypedDict):
    job_text: str
    mode: str               # "all", "resume", or "cover-letter"
    latex_source: str        # original LaTeX source code
    tailored_latex: str      # LLM-optimized LaTeX source
    job_analysis: dict
    ats_match: dict
    iteration_count: int
    best_score: float
    output_dir: str          # Directory to save outputs
    filename_base: str       # Base filename for outputs
    pdf_path: Optional[str]  # Path to compiled PDF
    page_count: int          # Measured page count from compiled PDF
    length_iterations: int   # Count of length-reduction loops
    generate_cover_letter: bool
    cover_letter: dict


# ==========================================
# 4. Helper Functions
# ==========================================

def print_header(title: str):
    print(f"\n{title}")
    print("=" * 60)


def get_llm():
    """Get a configured Gemini LLM instance."""
    return ChatGoogleGenerativeAI(
        model="gemini-2.5-flash-lite", temperature=0,
        api_key=os.environ.get("GEMINI_API_KEY"), timeout=180,
        max_retries=1
    )


# ==========================================
# 5. Graph Nodes
# ==========================================

def parse_latex_node(state: ResumeState) -> dict:
    """Node 1: Load and validate the LaTeX source. (Already loaded via CLI, this is a pass-through.)"""
    print("📄 [Node 1] LaTeX resume loaded.")
    latex = state["latex_source"]
    print(f"   ✅ {len(latex)} characters, {latex.count(chr(10))} lines")
    # Quick sanity check
    if r"\begin{document}" not in latex or r"\end{document}" not in latex:
        raise ValueError("Invalid LaTeX: missing \\begin{document} or \\end{document}")
    return {}


def analyze_job_node(state: ResumeState) -> dict:
    """Node 2: Analyze the job description into structured requirements."""
    print("🤖 [Node 2] Analyzing job description...")
    llm = get_llm()
    chain = JOB_ANALYZER_PROMPT | llm.with_structured_output(JobAnalysis)
    result: JobAnalysis = chain.invoke({"job_text": state["job_text"]})
    print(f"   ✅ Role: {result.role_title} at {result.company}")
    print(f"   📋 Must-have: {len(result.must_have_skills)} skills | Nice-to-have: {len(result.nice_to_have_skills)} skills")
    return {"job_analysis": result.model_dump()}


def edit_latex_node(state: ResumeState) -> dict:
    """Node 3: LLM edits Skills, Experience, Projects in the LaTeX source."""
    iteration = state.get("iteration_count", 0)
    print(f"🤖 [Node 3] Editing LaTeX resume (iteration {iteration + 1})...")

    llm = get_llm()

    # Build improvement feedback from previous ATS verification
    improvement_feedback = ""
    if iteration > 0 and state.get("ats_match"):
        prev = state["ats_match"]
        feedback = prev.get("feedback", [])
        missing = prev.get("missing_skills", [])
        if feedback or missing:
            improvement_feedback = "PREVIOUS ATS VERIFICATION FEEDBACK (address these issues):\n"
            for fb in feedback:
                improvement_feedback += f"  - {fb}\n"
            if missing:
                improvement_feedback += f"  - Still missing: {', '.join(missing)}\n"

    # On first iteration use original, on subsequent use the last tailored version
    latex_to_edit = state["tailored_latex"] if (iteration > 0 and state.get("tailored_latex")) else state["latex_source"]

    chain = EDIT_LATEX_PROMPT | llm
    result = chain.invoke({
        "latex_source": latex_to_edit,
        "job_analysis": json.dumps(state["job_analysis"]),
        "improvement_feedback": improvement_feedback
    })

    # Extract content — handle both string and list responses from Gemini
    raw_content = result.content if hasattr(result, 'content') else str(result)
    if isinstance(raw_content, list):
        # Gemini can return a list of content blocks
        content = ""
        for block in raw_content:
            if isinstance(block, str):
                content += block
            elif hasattr(block, 'text'):
                content += block.text
            elif isinstance(block, dict) and 'text' in block:
                content += block['text']
    else:
        content = str(raw_content)

    # Strip any markdown fences
    if "```latex" in content:
        content = content.split("```latex", 1)[1]
        if "```" in content:
            content = content.rsplit("```", 1)[0]
    elif "```tex" in content:
        content = content.split("```tex", 1)[1]
        if "```" in content:
            content = content.rsplit("```", 1)[0]
    elif content.count("```") >= 2:
        parts = content.split("```")
        content = parts[1]
        if content.startswith("\n"):
            content = content[1:]

    content = content.strip()

    # Ensure it ends properly
    if not content.endswith(r"\end{document}"):
        # Try to find \end{document} and trim anything after it
        idx = content.rfind(r"\end{document}")
        if idx != -1:
            content = content[:idx + len(r"\end{document}")]

    print(f"   ✅ LaTeX edited ({len(content)} characters)")

    return {
        "tailored_latex": content,
        "iteration_count": iteration + 1
    }


def verify_ats_node(state: ResumeState) -> dict:
    """Node 4: Verify the tailored resume against ATS standards."""
    iteration = state.get("iteration_count", 1)
    print(f"🤖 [Node 4] Verifying ATS compatibility (iteration {iteration})...")

    llm = get_llm()
    chain = VERIFY_ATS_PROMPT | llm.with_structured_output(ATSVerification)

    result: ATSVerification = chain.invoke({
        "resume_content": state.get("tailored_latex", ""),
        "job_analysis": json.dumps(state["job_analysis"])
    })

    best = max(state.get("best_score", 0), result.score)
    print(f"   ► ATS Score: {result.score}% | Best: {best}%")
    print(f"   ► Matched: {len(result.matched_skills)} | Missing: {len(result.missing_skills)}")
    print(f"   ► Acceptable: {'✅ Yes' if result.is_acceptable else '❌ No'}")

    return {"ats_match": result.model_dump(), "best_score": best}


def should_iterate(state: ResumeState) -> str:
    """Decide whether to re-edit or finalize."""
    iteration = state.get("iteration_count", 0)
    ats = state.get("ats_match", {})
    is_acceptable = ats.get("is_acceptable", False)

    MAX_ITERATIONS = 2

    if iteration >= MAX_ITERATIONS:
        print(f"   ⏹ Max iterations ({MAX_ITERATIONS}) reached. Finalizing.")
        return "compile_pdf"

    if is_acceptable:
        print(f"   ✅ ATS score acceptable ({ats.get('score', 0)}%). Finalizing.")
        return "compile_pdf"

    print(f"   🔄 ATS score not acceptable. Re-editing... (iteration {iteration + 1}/{MAX_ITERATIONS})")
    return "re_edit"

def compile_pdf_node(state: ResumeState) -> dict:
    """Node: Compile the LaTeX to PDF and store the path in state."""
    print("🌐 [Compile Node] Compiling LaTeX to PDF...")
    tex_content = state.get("tailored_latex", state.get("latex_source", ""))
    output_dir = state.get("output_dir", "output")
    filename_base = state.get("filename_base", "Resume")

    pdf_path = compile_latex_to_pdf(tex_content, output_dir, filename_base)
    return {"pdf_path": pdf_path}

def verify_length_node(state: ResumeState) -> dict:
    """Node: Check PDF page count to ensure it is exactly 1 page."""
    pdf_path = state.get("pdf_path")
    if not pdf_path or not os.path.exists(pdf_path):
        print("   ⚠ PDF not found, skipping length check.")
        return {"page_count": 0}

    try:
        with open(pdf_path, 'rb') as f:
            reader = pypdf.PdfReader(f)
            count = len(reader.pages)
            print(f"   📄 [Length Check] PDF is {count} page(s) long.")
            return {"page_count": count}
    except Exception as e:
        print(f"   ⚠ Failed to read PDF length: {e}")
        return {"page_count": 0}

def check_length_routing(state: ResumeState) -> str:
    """Route based on page count. Must be 1 page."""
    count = state.get("page_count", 0)
    iterations = state.get("length_iterations", 0)
    MAX_LENGTH_ITERATIONS = 2

    if count > 1 and iterations < MAX_LENGTH_ITERATIONS:
        print(f"   ✂ Resume is {count} pages. Routing to reduce_length_node (Attempt {iterations + 1}/{MAX_LENGTH_ITERATIONS}).")
        return "reduce_length"
    
    if count > 1:
        print(f"   ⚠ Resume is {count} pages, but max length-reduction iterations ({MAX_LENGTH_ITERATIONS}) reached. Proceeding.")
    
    return "cl_decision"

def reduce_length_node(state: ResumeState) -> dict:
    """Node: LLM explicitly cuts least important content to fit 1 page."""
    iterations = state.get("length_iterations", 0)
    print(f"✂ [Reduce Node] Editing LaTeX to force 1-page limit (Attempt {iterations + 1})...")

    llm = get_llm()
    chain = REDUCE_LENGTH_PROMPT | llm

    content = state.get("tailored_latex", "")
    if not content:
        content = state.get("latex_source", "")

    result = chain.invoke({
        "latex_source": content,
        "page_count": state.get("page_count", 2),
        "length_iterations": iterations + 1
    })

    raw_content = result.content if hasattr(result, 'content') else str(result)
    if isinstance(raw_content, list):
        content_str = ""
        for block in raw_content:
            if isinstance(block, str):
                content_str += block
            elif hasattr(block, 'text'):
                content_str += block.text
            elif isinstance(block, dict) and 'text' in block:
                content_str += block['text']
        raw_content = content_str
        
    if "```latex" in raw_content:
        raw_content = raw_content.split("```latex", 1)[1]
        if "```" in raw_content:
            raw_content = raw_content.rsplit("```", 1)[0]
    elif "```tex" in raw_content:
        raw_content = raw_content.split("```tex", 1)[1]
        if "```" in raw_content:
            raw_content = raw_content.rsplit("```", 1)[0]
    elif raw_content.count("```") >= 2:
        parts = raw_content.split("```")
        raw_content = parts[1]
        if raw_content.startswith("\n"):
            raw_content = raw_content[1:]

    raw_content = raw_content.strip()

    if not raw_content.endswith(r"\end{document}"):
        idx = raw_content.rfind(r"\end{document}")
        if idx != -1:
            raw_content = raw_content[:idx + len(r"\end{document}")]

    print(f"   ✅ LaTeX length reduced ({len(raw_content)} characters)")

    return {
        "tailored_latex": raw_content,
        "length_iterations": iterations + 1
    }


def generate_cover_letter_node(state: ResumeState) -> dict:
    """Node 5: Generate a tailored cover letter."""
    print("📝 [Node 5] Generating cover letter...")

    llm = get_llm()
    job = state.get("job_analysis", {})

    # Extract candidate name from LaTeX (look for the \huge \textbf{...} pattern)
    import re
    name_match = re.search(r'\\huge\s*\\textbf\{([^}]+)\}', state.get("tailored_latex", "") or state.get("latex_source", ""))
    candidate_name = name_match.group(1) if name_match else "Candidate"

    resume_content = state.get("tailored_latex", "") or state.get("latex_source", "")
    company_name = job.get("company") or "the company"
    role_title = job.get("role_title") or "the position"

    chain = COVER_LETTER_PROMPT | llm.with_structured_output(CoverLetter)
    result: CoverLetter = chain.invoke({
        "resume_content": resume_content,
        "job_analysis": json.dumps(job),
        "candidate_name": candidate_name,
        "company_name": company_name,
        "role_title": role_title
    })

    word_count = len(result.opening_paragraph.split()) + len(result.body_paragraph.split()) + len(result.closing_paragraph.split())
    print(f"   ✅ Cover letter generated for {role_title} at {company_name}")
    print(f"   📏 ~{word_count} words")

    return {"cover_letter": result.model_dump()}


def should_generate_cover_letter(state: ResumeState) -> str:
    """Route: generate cover letter or skip to compile."""
    if state.get("generate_cover_letter", False):
        print("   📝 Cover letter generation requested.")
        return "generate"
    else:
        print("   ⏩ Skipping cover letter.")
        return "skip"


def mode_router(state: ResumeState) -> List[str]:
    """Route based on mode: resume pipeline, cover-letter only, or both."""
    mode = state.get("mode", "all")
    routes = []
    if mode in ("all", "resume"):
        routes.append("edit_resume")
    if mode in ("all", "cover-letter"):
        routes.append("generate_cover_letter")
    
    print(f"   🛤 Routing to: {', '.join(routes)}")
    return routes


# ==========================================
# 6. LaTeX Compilation
# ==========================================

def compile_latex_to_pdf(tex_content: str, output_dir: str, filename_base: str) -> Optional[str]:
    """
    Compile LaTeX to PDF via online API directly (bypass local to save time).
    Returns path to PDF or None.
    """
    os.makedirs(output_dir, exist_ok=True)

    tex_path = os.path.join(output_dir, f"{filename_base}.tex")
    with open(tex_path, "w", encoding="utf-8") as f:
        f.write(tex_content)
    print(f"   💾 LaTeX source saved: {tex_path}")

    # Directly use online API to save time
    print("   🌐 Compiling PDF via online API...")
    pdf_path = _compile_online(tex_content, output_dir, filename_base)
    if pdf_path:
        return pdf_path

    print("   ❌ Compilation failed. The .tex file has been saved — compile manually.")
    return None


def _compile_local(tex_path: str, output_dir: str) -> Optional[str]:
    """Compile with local pdflatex."""
    try:
        subprocess.run(["pdflatex", "--version"], capture_output=True, check=True, timeout=10)
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None

    try:
        for _ in range(2):  # Run twice for cross-references
            subprocess.run(
                ["pdflatex", "-interaction=nonstopmode", "-output-directory", output_dir, tex_path],
                capture_output=True, text=True, timeout=60
            )

        base = os.path.splitext(os.path.basename(tex_path))[0]
        pdf_path = os.path.join(output_dir, f"{base}.pdf")

        if os.path.isfile(pdf_path):
            # Clean auxiliary files
            for ext in [".aux", ".log", ".out", ".fls", ".fdb_latexmk", ".synctex.gz"]:
                aux = os.path.join(output_dir, f"{base}{ext}")
                if os.path.isfile(aux):
                    os.remove(aux)
            print(f"   ✅ PDF compiled: {pdf_path}")
            return pdf_path
        else:
            print("   ❌ pdflatex produced no PDF.")
            log_path = os.path.join(output_dir, f"{base}.log")
            if os.path.isfile(log_path):
                with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f.readlines()[-15:]:
                        print(f"      {line.rstrip()}")
            return None
    except Exception as e:
        print(f"   ❌ pdflatex error: {e}")
        return None


def _compile_online(tex_content: str, output_dir: str, filename_base: str) -> Optional[str]:
    """Compile via latex.ytotech.com free API."""
    try:
        resp = requests.post(
            "https://latex.ytotech.com/builds/sync",
            json={"compiler": "pdflatex", "resources": [{"main": True, "content": tex_content}]},
            timeout=30
        )
        if resp.status_code in (200, 201) and "application/pdf" in resp.headers.get("content-type", ""):
            pdf_path = os.path.join(output_dir, f"{filename_base}.pdf")
            with open(pdf_path, "wb") as f:
                f.write(resp.content)
            print(f"   ✅ PDF compiled (online): {pdf_path}")
            return pdf_path
        else:
            print(f"   ❌ Online API error: {resp.status_code}")
            return None
    except Exception as e:
        print(f"   ❌ Online API error: {e}")
        return None


# ==========================================
# 7. Graph Construction
# ==========================================

def build_graph() -> StateGraph:
    """Build the LangGraph workflow."""
    graph = StateGraph(ResumeState)

    # Nodes
    graph.add_node("parse_latex", parse_latex_node)
    graph.add_node("analyze_job", analyze_job_node)
    graph.add_node("edit_latex", edit_latex_node)
    graph.add_node("verify_ats", verify_ats_node)
    graph.add_node("compile_pdf", compile_pdf_node) # Added compile_pdf node
    graph.add_node("verify_length", verify_length_node) # Added verify_length node
    graph.add_node("reduce_length", reduce_length_node) # Added reduce_length node
    graph.add_node("generate_cover_letter", generate_cover_letter_node)

    # START → parallel: parse_latex + analyze_job
    graph.add_edge(START, "parse_latex")
    graph.add_edge(START, "analyze_job")

    # Fan-in → mode router
    graph.add_node("router", lambda state: {})
    graph.add_edge("parse_latex", "router")
    graph.add_edge("analyze_job", "router")

    # Parallel branching from router
    graph.add_conditional_edges("router", mode_router, {
        "edit_resume": "edit_latex",
        "generate_cover_letter": "generate_cover_letter"
    })

    # Resume pipeline: edit → verify → (loop or compile)
    graph.add_edge("edit_latex", "verify_ats")

    graph.add_conditional_edges("verify_ats", should_iterate, {
        "re_edit": "edit_latex",
        "compile_pdf": "compile_pdf"
    })

    # PDF length loop
    graph.add_edge("compile_pdf", "verify_length")
    
    graph.add_conditional_edges("verify_length", check_length_routing, {
        "reduce_length": "reduce_length",
        "cl_decision": END
    })
    
    graph.add_edge("reduce_length", "compile_pdf")
    graph.add_edge("generate_cover_letter", END)

    return graph


# ==========================================
# 8. Workflow Runner
# ==========================================

def run_workflow(latex_path: str, job_text: str, mode: str = "all") -> dict:
    """
    Run the full workflow once.
    """
    load_dotenv()

    if not os.path.isfile(latex_path):
        raise FileNotFoundError(f"LaTeX file not found: {latex_path}")

    with open(latex_path, "r", encoding="utf-8") as f:
        latex_source = f.read()

    # Extract candidate name and set up paths before invoke
    import re
    name_match = re.search(r'\\huge\s*\\textbf\{([^}]+)\}', latex_source)
    candidate_name = name_match.group(1) if name_match else "Candidate"
    
    first_name = candidate_name.split()[0] if candidate_name else "Resume"
    first_name = "".join(c for c in first_name if c.isalnum())
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename_base = f"{first_name}_{timestamp}"

    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(output_dir, exist_ok=True)

    generate_cl = mode in ("all", "cover-letter")

    graph = build_graph()
    app = graph.compile()

    # SINGLE INVOKE
    print_header("🔄 Running Optimized Workflow")
    final_state = app.invoke({
        "job_text": job_text,
        "mode": mode,
        "latex_source": latex_source,
        "tailored_latex": "",
        "job_analysis": {},
        "ats_match": {},
        "iteration_count": 0,
        "best_score": 0.0,
        "output_dir": output_dir,
        "filename_base": filename_base,
        "pdf_path": None,
        "page_count": 0,
        "length_iterations": 0,
        "generate_cover_letter": generate_cl,
        "cover_letter": {}
    })

    tailored_latex = final_state.get("tailored_latex", "")
    ats_match = final_state.get("ats_match", {})
    cover_letter_data = final_state.get("cover_letter", {})

    output_files = []

    # Rename files to include actual company name from job_analysis if available
    company = final_state.get("job_analysis", {}).get("company")
    if company:
        company_clean = "".join(c for c in company if c.isalnum() or c == " ").strip().replace(" ", "")
        new_filename_base = f"{first_name}_{company_clean}_{timestamp}"
        
        # Rename the compiled PDF and .tex if they exist
        old_pdf = os.path.join(output_dir, f"{filename_base}.pdf")
        new_pdf = os.path.join(output_dir, f"{new_filename_base}.pdf")
        if os.path.isfile(old_pdf):
            os.rename(old_pdf, new_pdf)
            
        old_tex = os.path.join(output_dir, f"{filename_base}.tex")
        new_tex = os.path.join(output_dir, f"{new_filename_base}.tex")
        if os.path.isfile(old_tex):
            os.rename(old_tex, new_tex)
            
        filename_base = new_filename_base

    if mode != "cover-letter" and tailored_latex:
        pdf_path = os.path.join(output_dir, f"{filename_base}.pdf")
        if os.path.isfile(pdf_path):
            output_files.append({"name": os.path.basename(pdf_path), "type": "resume_pdf", "path": pdf_path})
        tex_path = os.path.join(output_dir, f"{filename_base}.tex")
        if os.path.isfile(tex_path):
            output_files.append({"name": os.path.basename(tex_path), "type": "resume_tex", "path": tex_path})

    # Save cover letter
    cover_letter_text = ""
    if cover_letter_data and cover_letter_data.get("opening_paragraph"):
        cover_letter_text = format_cover_letter(cover_letter_data, candidate_name)
        cl_path = os.path.join(output_dir, f"{filename_base}_CoverLetter.txt")
        with open(cl_path, "w", encoding="utf-8") as f:
            f.write(cover_letter_text)
        output_files.append({"name": f"{filename_base}_CoverLetter.txt", "type": "cover_letter", "path": cl_path})

    return {
        "tailored_latex": tailored_latex,
        "ats_score": ats_match.get("score"),
        "ats_match": ats_match,
        "cover_letter": cover_letter_data,
        "cover_letter_text": cover_letter_text,
        "candidate_name": candidate_name,
        "iterations": final_state.get("iteration_count", 0),
        "files": output_files
    }


def format_cover_letter(data: dict, name: str) -> str:
    """Format cover letter as plain text."""
    recipient = data.get("recipient_name", "Hiring Manager")
    return "\n".join([
        name, "",
        f"Dear {recipient},", "",
        data.get("opening_paragraph", ""), "",
        data.get("body_paragraph", ""), "",
        data.get("closing_paragraph", ""), "",
        "Sincerely,", name
    ])


# ==========================================
# 9. CLI Entry Point
# ==========================================

def main():
    if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8')

    parser = argparse.ArgumentParser(description="ATS Resume Tailoring Agent — LaTeX Workflow")
    parser.add_argument("--mode", choices=["all", "resume", "cover-letter"], default="all",
                        help="'all' (resume + cover letter), 'resume' only, 'cover-letter' only")
    parser.add_argument("--latex", default="input/resume.tex",
                        help="Path to your LaTeX resume (.tex)")
    parser.add_argument("--job", default="input/job.txt",
                        help="Path to job description text file")
    args = parser.parse_args()

    load_dotenv()

    if not os.environ.get("GEMINI_API_KEY"):
        print("❌ GEMINI_API_KEY not set in .env")
        sys.exit(1)

    mode = args.mode
    latex_path = args.latex
    job_path = args.job

    # Validate inputs
    if not os.path.isfile(latex_path):
        print(f"❌ LaTeX file not found: {latex_path}")
        sys.exit(1)
    if not os.path.isfile(job_path):
        print(f"❌ Job description not found: {job_path}")
        sys.exit(1)

    print_header("🚀 ATS Resume Tailoring Agent (LaTeX Workflow)")
    mode_labels = {"all": "Resume + Cover Letter", "resume": "Resume Only", "cover-letter": "Cover Letter Only"}
    print(f"   Mode: {mode_labels[mode]}")
    print(f"   LaTeX: {latex_path}")
    print(f"   JD: {job_path}")

    try:
        with open(latex_path, "r", encoding="utf-8") as f:
            latex_source = f.read()
        with open(job_path, "r", encoding="utf-8") as f:
            job_text = f.read().strip()

        # Extract candidate name and set up paths before invoke
        import re
        name_match = re.search(r'\\huge\s*\\textbf\{([^}]+)\}', latex_source)
        candidate_name = name_match.group(1) if name_match else "Candidate"
        first_name = "".join(c for c in candidate_name.split()[0] if c.isalnum()) if candidate_name else "Resume"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename_base = f"{first_name}_{timestamp}"

        output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
        os.makedirs(output_dir, exist_ok=True)

        generate_cl = mode in ("all", "cover-letter")

        graph = build_graph()
        app = graph.compile()

        print_header("🔄 Running Optimized Workflow")
        final_state = app.invoke({
            "job_text": job_text,
            "mode": mode,
            "latex_source": latex_source,
            "tailored_latex": "",
            "job_analysis": {},
            "ats_match": {},
            "iteration_count": 0,
            "best_score": 0.0,
            "output_dir": output_dir,
            "filename_base": filename_base,
            "pdf_path": None,
            "page_count": 0,
            "length_iterations": 0,
            "generate_cover_letter": generate_cl,
            "cover_letter": {}
        })

        # Results
        ats = final_state.get("ats_match", {})
        tailored = final_state.get("tailored_latex", "")
        iterations = final_state.get("iteration_count", 0)
        cover_letter_data = final_state.get("cover_letter", {})

        # Rename files to include actual company name from job_analysis if available
        company = final_state.get("job_analysis", {}).get("company")
        if company:
            company_clean = "".join(c for c in company if c.isalnum() or c == " ").strip().replace(" ", "")
            new_filename_base = f"{first_name}_{company_clean}_{timestamp}"
            
            old_pdf = os.path.join(output_dir, f"{filename_base}.pdf")
            new_pdf = os.path.join(output_dir, f"{new_filename_base}.pdf")
            if os.path.isfile(old_pdf):
                os.rename(old_pdf, new_pdf)
                
            old_tex = os.path.join(output_dir, f"{filename_base}.tex")
            new_tex = os.path.join(output_dir, f"{new_filename_base}.tex")
            if os.path.isfile(old_tex):
                os.rename(old_tex, new_tex)
                
            filename_base = new_filename_base

        if mode != "cover-letter" and tailored:
            print_header("✅ RESUME TAILORING COMPLETE")
            print(f"\n📊 ATS Score: {ats.get('score', 'N/A')}%")
            print(f"   Iterations: {iterations}")
            print(f"   Matched: {len(ats.get('matched_skills', []))}")
            for s in ats.get('matched_skills', []):
                print(f"      ✅ {s}")
            print(f"   Missing: {len(ats.get('missing_skills', []))}")
            for s in ats.get('missing_skills', []):
                print(f"      ❌ {s}")

            pdf_path = os.path.join(output_dir, f"{filename_base}.pdf")
            if os.path.isfile(pdf_path):
                print(f"\n🎉 PDF: {pdf_path}")
            else:
                tex_out = os.path.join(output_dir, f"{filename_base}.tex")
                print(f"\n📄 .tex saved: {tex_out} — compile manually with pdflatex")
        else:
            print_header("✅ COMPLETE")

        # Cover letter
        if cover_letter_data and cover_letter_data.get("opening_paragraph"):
            cover_text = format_cover_letter(cover_letter_data, candidate_name)

            cl_path = os.path.join(output_dir, f"{filename_base}_CoverLetter.txt")
            with open(cl_path, "w", encoding="utf-8") as f:
                f.write(cover_text)
            print(f"\n📝 Cover letter: {cl_path}")

            print_header("📝 COVER LETTER PREVIEW")
            print(cover_text)

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
