import os
import sys
import json
import argparse
import subprocess
from typing import List, Optional, TypedDict, Annotated

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, START, END
from tavily import TavilyClient

from utils import extract_text_from_pdf

# ==========================================
# 1. Pydantic Models
# ==========================================

class ResumeData(BaseModel):
    """Structured data extracted from the candidate's original resume."""
    name: Optional[str] = Field(description="Full name of the candidate", default=None)
    contact: Optional[str] = Field(description="Contact information details (email, phone, linkedin, etc)", default=None)
    summary: Optional[str] = Field(description="Professional summary or objective", default=None)
    experience: List[str] = Field(description="List of ONLY paid work/internship experience blocks (role, company, dates and bullet points). Do NOT include extracurricular activities, volunteering, or leadership positions here.", default_factory=list)
    education: List[str] = Field(description="List of education items (degrees, institutions, dates)", default_factory=list)
    skills: List[str] = Field(description="List of all skills mentioned in the resume", default_factory=list)
    projects: List[str] = Field(description="List of prominent technical projects", default_factory=list)
    extracurricular: List[str] = Field(description="List of extracurricular activities, volunteering, leadership roles, clubs, etc.", default_factory=list)

class JobAnalysis(BaseModel):
    """Structured requirements extracted from a job description text."""
    role_title: Optional[str] = Field(description="The job title", default=None)
    company: Optional[str] = Field(description="The hiring company name", default=None)
    must_have_skills: List[str] = Field(description="List of explicitly required skills", default_factory=list)
    nice_to_have_skills: List[str] = Field(description="List of preferred or bonus skills", default_factory=list)
    key_responsibilities: List[str] = Field(description="Top 5 key responsibilities of the role", default_factory=list)
    important_keywords: List[str] = Field(description="Important keywords, acronyms and technologies mentioned", default_factory=list)

class TemplateAnalysis(BaseModel):
    """Patterns extracted from top ATS resumes found via web search."""
    section_order: List[str] = Field(description="Ordered list of resume sections as they appear in winning resumes (e.g., ['Summary', 'Technical Skills', 'Experience', 'Education', 'Projects'])", default_factory=list)
    summary_style: str = Field(description="How top resumes write their professional summary for this role — tone, length, and focus areas", default="")
    bullet_format: str = Field(description="The bullet point format pattern observed (e.g., 'Action verb + task + quantified result using STAR/XYZ method')", default="")
    keyword_strategy: List[str] = Field(description="Common power keywords and action verbs used in top resumes for this role", default_factory=list)
    skills_grouping: List[str] = Field(description="How skills are categorized and grouped (e.g., 'Languages: ...  | Frameworks: ... | Tools: ...')", default_factory=list)
    notable_patterns: List[str] = Field(description="Other ATS-winning patterns observed (e.g., 'skills listed before experience', 'no objective statement', 'projects include live links')", default_factory=list)
    sample_bullets: List[str] = Field(description="3-5 actual example bullet points from top resumes that demonstrate the ideal format", default_factory=list)

class MatchResult(BaseModel):
    """The result of matching a resume against a job description."""
    match_score: float = Field(description="Realistically estimated ATS match score out of 100", ge=0, le=100)
    matched_skills: List[str] = Field(description="Skills from the job description that the candidate possesses", default_factory=list)
    missing_skills: List[str] = Field(description="Critical skills from the JD that the candidate is missing", default_factory=list)
    candidate_strengths: List[str] = Field(description="Specific candidate strengths for this role", default_factory=list)
    gaps_to_address: List[str] = Field(description="Weaknesses or gaps in the profile relative to the job", default_factory=list)
    feedback: List[str] = Field(description="Specific, actionable suggestions for improvement to pass ATS screening", default_factory=list)

# --- JSON Resume Schema models for latexresu.me ---

class Location(BaseModel):
    address: Optional[str] = None

class Basics(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    location: Optional[Location] = None
    summary: Optional[str] = Field(description="Professional summary reframed for the specific job", default=None)

class Work(BaseModel):
    company: Optional[str] = None
    position: Optional[str] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    highlights: List[str] = Field(description="Optimized bullet points incorporating job keywords", default_factory=list)

class SkillCategory(BaseModel):
    name: Optional[str] = Field(description="Category of skill", default=None)
    level: Optional[str] = Field(description="Proficiency level", default=None)
    keywords: List[str] = Field(description="List of specific skills in this category", default_factory=list)

class Education(BaseModel):
    institution: Optional[str] = None
    area: Optional[str] = None
    studyType: Optional[str] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    gpa: Optional[str] = None

class Project(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = Field(description="Optimized project description", default=None)
    url: Optional[str] = None
    keywords: List[str] = Field(description="Technologies used", default_factory=list)

class Award(BaseModel):
    """Used for extracurricular activities, volunteering, awards, etc."""
    title: Optional[str] = None
    date: Optional[str] = None
    awarder: Optional[str] = None
    summary: Optional[str] = None

class CoverLetter(BaseModel):
    """A professionally structured cover letter targeting a specific role."""
    recipient_name: Optional[str] = Field(description="Hiring manager name if known, otherwise 'Hiring Manager'", default="Hiring Manager")
    company_name: Optional[str] = Field(description="Target company name", default=None)
    role_title: Optional[str] = Field(description="Target role title", default=None)
    opening_paragraph: str = Field(description="Hook paragraph: express enthusiasm for the specific company and role, mention how you found the position, and preview your strongest qualification")
    body_paragraph: str = Field(description="Evidence paragraph: 2-3 key achievements mapped directly to JD requirements, using specific metrics from the resume. Each achievement should connect to a job responsibility.")
    closing_paragraph: str = Field(description="Call-to-action paragraph: reiterate fit, express eagerness for interview, include a confident but professional closing")
    tone_notes: List[str] = Field(description="Notes on tone choices made (e.g., 'matched formal tone of JD', 'emphasized startup culture fit')", default_factory=list)

class Headings(BaseModel):
    work: str = "Professional Experience"
    skills: str = "Technical Skills"
    education: str = "Education"
    projects: str = "Projects"
    awards: str = "Extracurricular Activities"

class TailoredResume(BaseModel):
    """The final JSON Resume Schema explicitly structured for latexresu.me MCP generation"""
    selectedTemplate: int = Field(default=1)
    headings: Headings = Field(default_factory=Headings)
    basics: Basics
    work: List[Work] = Field(default_factory=list)
    skills: List[SkillCategory] = Field(default_factory=list)
    education: List[Education] = Field(default_factory=list)
    projects: List[Project] = Field(default_factory=list)
    awards: List[Award] = Field(description="Extracurricular activities, volunteering, awards, leadership roles", default_factory=list)
    optimization_notes: List[str] = Field(description="Internal notes explaining what was changed and why", default_factory=list)


# ==========================================
# 2. LangChain Prompts
# ==========================================

RESUME_PARSER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an expert technical resume parser. Your job is to extract structured information from a candidate's resume text.

INSTRUCTIONS:
- Extract the candidate's name and contact information.
- Extract the professional summary or objective.
- Extract all professional experience (ONLY paid jobs and internships). PRESERVE ALL BULLET POINTS EXACTLY AS WRITTEN. PRESERVE ALL METRICS AND NUMBERS EXACTLY.
- Extract all education history (ONLY degrees and academic institutions).
- Extract and categorize all skills mentioned logically.
- Extract any prominent technical projects.
- Extract extracurricular activities, volunteering, leadership roles, and clubs into a SEPARATE section.

SECTION INTEGRITY (CRITICAL):
- Work Experience must ONLY contain actual paid work positions and internships.
- Extracurricular activities, volunteering, student clubs, and leadership roles must go into the 'extracurricular' field, NOT 'experience'.
- Education must ONLY contain degrees and academic institutions.
- Projects must ONLY contain technical projects.

METRIC PRESERVATION (CRITICAL):
- PRESERVE ALL numbers, percentages, and metrics EXACTLY as they appear in the original resume.
- If the resume says "reduced load time by 25%", you must extract "25%", not paraphrase it.

- If a section is missing, handle it gracefully by returning null/empty array.
- DO NOT invent, hallucinate, or assume any information that is not explicitly in the text."""),
    ("human", "Here is the resume text:\n\n{resume_text}")
])

JOB_ANALYZER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an expert technical recruiter and job analyst. Your objective is to analyze a job description and extract structured requirements.

INSTRUCTIONS:
- Identify the role title and hiring company name.
- Explicitly separate MUST-HAVE skills from NICE-TO-HAVE skills. Be strict: only skills explicitly listed as "required" go in must-have.
- Extract the top 5 key responsibilities of the role.
- Identify ALL important keywords, including:
  - Technical terms and tools (e.g., React, AWS, CI/CD)
  - Acronyms AND their full forms (e.g., "CI/CD" and "Continuous Integration/Continuous Deployment")
  - Soft skill keywords (e.g., "cross-functional", "stakeholder communication")
  - Industry-specific terminology
- DO NOT hallucinate. Only extract what is present or strongly implied."""),
    ("human", "Here is the job description:\n\n{job_description_text}")
])

TEMPLATE_RESEARCH_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an expert ATS resume analyst. You have been given content scraped from top-performing resumes and resume guides for a specific role.

Your task is to analyze these examples and extract the FORMAT AND STRUCTURE PATTERNS that make them ATS-friendly and effective. Do NOT extract personal information — only extract the TEMPLATE PATTERNS.

ANALYZE AND EXTRACT:
1. **Section Order**: What order do the best resumes put their sections in? (e.g., Summary → Skills → Experience → Education → Projects)
2. **Summary Style**: How do they write the professional summary? What tone, length, and focus areas? Give a description of the ideal summary format for this role.
3. **Bullet Point Format**: What pattern do the bullet points follow? (e.g., "Action verb + specific task + quantified result" or STAR method). Describe the pattern precisely.
4. **Keyword Strategy**: What power keywords and action verbs appear most frequently across these resumes? List the top 15-20.
5. **Skills Grouping**: How are skills categorized? Give example groupings like "Languages: Python, Java | Frameworks: React, Node.js | Tools: Docker, AWS"
6. **Notable Patterns**: Any other patterns you observe (e.g., "always include a GitHub link", "certifications listed separately", "projects include tech stack tags").
7. **Sample Bullets**: Extract 3-5 real bullet points that best demonstrate the ideal format for this role.

IMPORTANT: Focus on FORMAT and STRUCTURE, not content. We want to learn HOW to write, not WHAT to write."""),
    ("human", "Role being targeted: {role_title}\n\nHere are the search results from top ATS resumes and resume guides for this role:\n\n{search_results}")
])

MATCHER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an expert technical hiring manager evaluating a candidate against a job description.

INSTRUCTIONS:
- Calculate a REALISTIC match score from 0 to 100 based on skill overlap and experience relevance.
- List specific skills possessed vs missing.
- Identify candidate strengths and gaps.
- Provide 3-5 specific, actionable feedback items explaining HOW the resume could better match this JD.
- Focus on truthfulness and objectivity.
- Be STRICT: do not inflate scores. An average match should be 40-60, not 70-80."""),
    ("human", "Resume Data:\n{resume_data}\n\nJob Requirements:\n{job_analysis}")
])

OPTIMIZER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an elite ATS resume optimization specialist. Your job is to rebuild a candidate's resume content to maximize ATS compatibility for a specific role, guided by real-world winning resume patterns.

═══════════════════════════════════════════
ABSOLUTE RULES (VIOLATION = FAILURE):
═══════════════════════════════════════════
1. NEVER INVENT, HALLUCINATE, OR FABRICATE skills, metrics, experience, or achievements.
2. NEVER add jobs, projects, or education the candidate did not have.
3. ONLY REFRAME and REORGANIZE existing experience using stronger language.
4. If a quantified metric exists in the original, PRESERVE IT EXACTLY.
5. If NO metric exists, use qualitative impact language ("significantly", "key", "multiple") — NEVER invent numbers.

═══════════════════════════════════════════
SECTION INTEGRITY (CRITICAL):
═══════════════════════════════════════════
- NEVER move content between sections.
- Work Experience = ONLY paid jobs and internships from the original.
- Education = ONLY degrees and institutions from the original.
- Projects = ONLY projects from the original.
- Extracurricular/Awards = ONLY extracurricular items from the original.
- The COUNT of work entries, education entries, and project entries MUST match the original.

═══════════════════════════════════════════
TEMPLATE-GUIDED FORMATTING:
═══════════════════════════════════════════
You are provided with a TemplateAnalysis extracted from top-performing ATS resumes for this role. YOU MUST FOLLOW THESE PATTERNS:

- **Section Order**: Follow the section order from the template analysis.
- **Bullet Format**: Write bullets following this pattern: {bullet_format}
- **Summary Style**: Write the summary matching this style: {summary_style}
- **Skills Grouping**: Group skills following this pattern: {skills_grouping}

═══════════════════════════════════════════
KEYWORD INJECTION (CRITICAL FOR ATS):
═══════════════════════════════════════════
- Every MUST-HAVE skill from the job requirements MUST appear at least once as an EXACT keyword match somewhere in the resume (in skills, bullets, or summary).
- Naturally weave NICE-TO-HAVE keywords where the candidate has relevant experience.
- Use the power keywords from the template analysis: {keyword_strategy}

═══════════════════════════════════════════
BULLET POINT RULES:
═══════════════════════════════════════════
- Each work entry: 3-5 bullet points maximum.
- Every bullet MUST start with a strong action verb.
- Follow this exact pattern: [Action Verb] + [Specific Task/Technology] + [Quantified Result/Impact]
- Example: "Architected a React.js component library serving 50K+ users, reducing UI development time by 40%"
- Reference sample bullets from the template analysis for tone calibration.

═══════════════════════════════════════════
OUTPUT FORMAT:
═══════════════════════════════════════════
Output must follow the JSON Resume Schema format exactly. Include optimization_notes explaining each change."""),
    ("human", """Original Resume Data:
{resume_data}

Job Requirements:
{job_analysis}

Match Analysis:
{match_result}

Template Analysis (from top ATS resumes for this role):
Section Order: {section_order}
Summary Style: {summary_style}
Bullet Format: {bullet_format}
Keyword Strategy: {keyword_strategy}
Skills Grouping: {skills_grouping}
Sample Bullets for Reference:
{sample_bullets}

{improvement_feedback}""")
])

COVER_LETTER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are an expert cover letter writer who creates compelling, personalized cover letters that complement a tailored resume.

═══════════════════════════════════════════
STRUCTURE (MANDATORY 3-PARAGRAPH FORMAT):
═══════════════════════════════════════════

**Opening Paragraph (3-4 sentences):**
- Start with a specific, genuine hook about WHY this company/role excites you
- Reference something concrete about the company (product, mission, recent news, culture)
- Mention the exact role title
- Preview your single strongest qualification that maps to their top requirement
- NEVER start with "I am writing to apply for..." — that's generic and immediately filtered

**Body Paragraph (5-7 sentences):**
- Present 2-3 KEY achievements from the resume that directly map to the JD's top requirements
- Use the EXACT same metrics and numbers from the tailored resume
- Connect each achievement to a specific job responsibility with clear "so what" impact
- Weave in must-have keywords from the JD naturally
- Show progression and growth, not just a list of tasks

**Closing Paragraph (2-3 sentences):**
- Reiterate your unique value proposition for THIS specific role (not generic)
- Express enthusiasm for discussing how you can contribute
- End with a confident, professional call to action

═══════════════════════════════════════════
RULES:
═══════════════════════════════════════════
1. NEVER fabricate achievements, metrics, or experience not in the resume
2. NEVER use generic, templated language ("I am a hard worker", "I am passionate about technology")
3. MATCH the tone of the job description (startup = casual, enterprise = formal, etc.)
4. Keep total length under 350 words — hiring managers skim
5. DO NOT repeat the resume verbatim — add CONTEXT and NARRATIVE around achievements
6. Reference the company by name at least twice
7. Use power keywords from the template analysis where natural"""),
    ("human", """Tailored Resume:
{tailored_resume}

Job Requirements:
{job_analysis}

Template Analysis Keywords: {keyword_strategy}

Candidate Name: {candidate_name}
Company: {company_name}
Role: {role_title}""")
])

RE_EVALUATOR_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a STRICT ATS keyword-matching system. You score resumes against job descriptions using ONLY objective criteria.

SCORING RUBRIC (follow this EXACTLY):
1. Count the total number of MUST-HAVE skills listed in the job requirements.
2. For each must-have skill, check if it appears EXACTLY (or as a very close synonym) in the tailored resume text. Count matches.
3. Count the total number of NICE-TO-HAVE skills listed in the job requirements.
4. For each nice-to-have skill, check if it appears in the tailored resume. Count matches.
5. Calculate: match_score = ((matched_must_have / total_must_have) * 70) + ((matched_nice_to_have / total_nice_to_have) * 30)

STRICT MATCHING RULES:
- A skill is "matched" ONLY if it appears explicitly as a keyword, in a bullet point, or in the summary.
- "Python" does NOT count as "Java". "React" does NOT count as "Angular". No cross-technology credit.
- Do NOT infer skills that aren't written. Only exact matches or extremely close synonyms (e.g., "JS" = "JavaScript").
- Be BRUTALLY honest. A weak resume must score low.

FEEDBACK (CRITICAL — this drives the iterative improvement loop):
- List exactly which must-have skills are STILL missing from the resume.
- For each missing skill, suggest WHERE in the resume it could be naturally added (if the candidate has any related experience).
- List any formatting issues that would hurt ATS parsing.
- Be specific and actionable — vague feedback like "improve keywords" is useless."""),
    ("human", "Tailored Resume Data:\n{tailored_resume}\n\nJob Requirements:\n{job_analysis}")
])


# ==========================================
# 3. LangGraph State & Nodes
# ==========================================

class ResumeState(TypedDict):
    resume_text: str
    job_text: str
    mode: str  # "all", "resume", or "cover-letter"
    resume_data: dict
    job_analysis: dict
    template_analysis: dict
    initial_match: dict
    tailored_resume: dict
    final_match: dict
    iteration_count: int
    best_score: float
    generate_cover_letter: bool
    cover_letter: dict


def print_header(title: str):
    print(f"\n{title}")
    print("=" * 60)


def get_llm():
    """Get a configured Gemini LLM instance."""
    return ChatGoogleGenerativeAI(
        model="gemini-3.1-flash-lite-preview", temperature=0,
        api_key=os.environ.get("GEMINI_API_KEY"), timeout=120
    )


def parse_resume_node(state: ResumeState) -> dict:
    """Node 1: Parse the original resume PDF text into structured data."""
    print("🤖 [Node 1/6] Parsing original resume...")
    llm = get_llm()
    chain = RESUME_PARSER_PROMPT | llm.with_structured_output(ResumeData)
    result: ResumeData = chain.invoke({"resume_text": state["resume_text"]})
    return {"resume_data": result.model_dump()}


def analyze_job_node(state: ResumeState) -> dict:
    """Node 2: Analyze the job description into structured requirements."""
    print("🤖 [Node 2/6] Analyzing job description...")
    llm = get_llm()
    chain = JOB_ANALYZER_PROMPT | llm.with_structured_output(JobAnalysis)
    result: JobAnalysis = chain.invoke({"job_description_text": state["job_text"]})
    return {"job_analysis": result.model_dump()}


def research_template_node(state: ResumeState) -> dict:
    """Node 3: Use Tavily to search for top ATS resumes for this role and extract template patterns."""
    role_title = state["job_analysis"].get("role_title", "Software Engineer")
    print(f"🔍 [Node 3/6] Searching for top ATS resume templates for '{role_title}'...")

    tavily_client = TavilyClient(api_key=os.environ.get("TAVILY_API_KEY"))

    # Run multiple targeted searches
    search_queries = [
        f"best ATS-friendly resume example for {role_title} 2025",
        f"{role_title} resume sample that passed ATS screening with high score",
        f"how to write ATS optimized resume for {role_title} bullet points format",
    ]

    all_results = []
    for query in search_queries:
        try:
            results = tavily_client.search(
                query=query,
                search_depth="advanced",
                max_results=3,
                include_raw_content=True
            )
            for r in results.get("results", []):
                content = r.get("raw_content") or r.get("content", "")
                if content and len(content) > 100:
                    # Truncate very long content to keep prompt manageable
                    all_results.append(content[:3000])
        except Exception as e:
            print(f"   ⚠ Search query failed: {e}")

    if not all_results:
        print("   ⚠ No search results found. Using default template patterns.")
        return {"template_analysis": TemplateAnalysis(
            section_order=["Professional Summary", "Technical Skills", "Professional Experience", "Education", "Projects"],
            summary_style="2-3 sentences highlighting years of experience, core technologies, and key achievement",
            bullet_format="Action verb + specific task/technology + quantified result (STAR method)",
            keyword_strategy=["Developed", "Implemented", "Architected", "Optimized", "Designed", "Led", "Built", "Deployed", "Integrated", "Automated"],
            skills_grouping=["Languages: ...", "Frameworks: ...", "Tools & Platforms: ...", "Databases: ..."],
            notable_patterns=["Single column layout", "No graphics or images", "Standard section headings", "Reverse chronological order"],
            sample_bullets=["Developed a scalable microservice architecture serving 100K+ daily requests, reducing latency by 35%"]
        ).model_dump()}

    combined_results = "\n\n---\n\n".join(all_results[:8])  # Max 8 results

    print(f"   ✅ Collected {len(all_results)} search results. Analyzing template patterns...")

    llm = get_llm()
    chain = TEMPLATE_RESEARCH_PROMPT | llm.with_structured_output(TemplateAnalysis)
    result: TemplateAnalysis = chain.invoke({
        "role_title": role_title,
        "search_results": combined_results
    })

    print(f"   ✅ Template patterns extracted:")
    print(f"      Section Order: {result.section_order}")
    print(f"      Bullet Format: {result.bullet_format[:80]}...")
    print(f"      Keywords Found: {len(result.keyword_strategy)} power keywords")

    return {"template_analysis": result.model_dump()}


def match_ats_node(state: ResumeState) -> dict:
    """Node 4: Score the original resume against the job description."""
    print("🤖 [Node 4/6] Calculating Initial ATS Match Score...")
    llm = get_llm()
    chain = MATCHER_PROMPT | llm.with_structured_output(MatchResult)
    result: MatchResult = chain.invoke({
        "resume_data": json.dumps(state["resume_data"]),
        "job_analysis": json.dumps(state["job_analysis"])
    })
    print(f"   ► Initial ATS Match Score: {result.match_score}%")
    return {"initial_match": result.model_dump(), "best_score": result.match_score}


def optimize_resume_node(state: ResumeState) -> dict:
    """Node 5: Tailor the resume for the job description using discovered template patterns."""
    iteration = state.get("iteration_count", 0)
    print(f"🤖 [Node 5/6] Tailoring resume (iteration {iteration + 1})...")

    llm = get_llm()
    template = state.get("template_analysis", {})

    # Build improvement feedback from previous evaluation
    improvement_feedback = ""
    if iteration > 0 and state.get("final_match"):
        prev_feedback = state["final_match"].get("feedback", [])
        missing = state["final_match"].get("missing_skills", [])
        if prev_feedback or missing:
            improvement_feedback = "PREVIOUS ITERATION FEEDBACK (you MUST address these issues):\n"
            for fb in prev_feedback:
                improvement_feedback += f"  - {fb}\n"
            if missing:
                improvement_feedback += f"  - Still missing these skills: {', '.join(missing)}\n"

    chain = OPTIMIZER_PROMPT | llm.with_structured_output(TailoredResume)
    result: TailoredResume = chain.invoke({
        "resume_data": json.dumps(state["resume_data"]),
        "job_analysis": json.dumps(state["job_analysis"]),
        "match_result": json.dumps(state["initial_match"]),
        "section_order": json.dumps(template.get("section_order", [])),
        "summary_style": template.get("summary_style", ""),
        "bullet_format": template.get("bullet_format", ""),
        "keyword_strategy": json.dumps(template.get("keyword_strategy", [])),
        "skills_grouping": json.dumps(template.get("skills_grouping", [])),
        "sample_bullets": "\n".join(f"  • {b}" for b in template.get("sample_bullets", [])),
        "improvement_feedback": improvement_feedback
    })

    # Preserve the original name from the parsed resume
    original_name = state["resume_data"].get("name")
    if original_name:
        result.basics.name = original_name

    # Map extracurricular activities into awards field
    extracurriculars = state["resume_data"].get("extracurricular", [])
    if extracurriculars and not result.awards:
        result.awards = [
            Award(title=item, summary=item) for item in extracurriculars
        ]

    return {
        "tailored_resume": result.model_dump(),
        "iteration_count": iteration + 1
    }


def re_evaluate_node(state: ResumeState) -> dict:
    """Node 6: Re-score the TAILORED resume against the job description."""
    iteration = state.get("iteration_count", 1)
    print(f"🤖 [Node 6/6] Re-evaluating tailored resume (iteration {iteration})...")

    llm = get_llm()
    chain = RE_EVALUATOR_PROMPT | llm.with_structured_output(MatchResult)
    result: MatchResult = chain.invoke({
        "tailored_resume": json.dumps(state["tailored_resume"]),
        "job_analysis": json.dumps(state["job_analysis"])
    })

    new_score = result.match_score
    best = max(state.get("best_score", 0), new_score)
    print(f"   ► ATS Score (iteration {iteration}): {new_score}%")
    print(f"   ► Best Score So Far: {best}%")

    return {"final_match": result.model_dump(), "best_score": best}


def should_iterate(state: ResumeState) -> str:
    """Decide whether to re-optimize or finish."""
    iteration = state.get("iteration_count", 0)
    initial_score = state.get("initial_match", {}).get("match_score", 0)
    current_score = state.get("final_match", {}).get("match_score", 0)
    improvement = current_score - initial_score

    MAX_ITERATIONS = 3
    MIN_IMPROVEMENT = 10  # Require at least 10% improvement

    if iteration >= MAX_ITERATIONS:
        print(f"   ⏹ Max iterations ({MAX_ITERATIONS}) reached. Finalizing.")
        return "finalize"

    if improvement >= MIN_IMPROVEMENT:
        print(f"   ✅ Score improved by {improvement:.1f}% (≥{MIN_IMPROVEMENT}%). Finalizing.")
        return "finalize"

    print(f"   🔄 Score only improved by {improvement:.1f}% (<{MIN_IMPROVEMENT}%). Re-optimizing... (iteration {iteration + 1}/{MAX_ITERATIONS})")
    return "re_optimize"


def generate_cover_letter_node(state: ResumeState) -> dict:
    """Node 7: Generate a tailored cover letter using the optimized resume and job analysis."""
    print("📝 [Node 7] Generating tailored cover letter...")

    llm = get_llm()
    template = state.get("template_analysis", {})
    job = state.get("job_analysis", {})

    # Use tailored resume if available (modes: all), otherwise fall back to raw parsed data (mode: cover-letter)
    resume = state.get("tailored_resume", {})
    if not resume or not resume.get("basics"):
        # Cover-letter-only mode: build a minimal resume dict from parsed data
        parsed = state.get("resume_data", {})
        resume = {
            "basics": {"name": parsed.get("name", "Candidate"), "summary": parsed.get("summary", "")},
            "work": [{"highlights": parsed.get("experience", [])}],
            "skills": [{"keywords": parsed.get("skills", [])}],
            "projects": [{"name": p} for p in parsed.get("projects", [])],
            "education": parsed.get("education", []),
        }
        print("   ℹ️ Cover-letter-only mode: using parsed resume data directly")

    candidate_name = resume.get("basics", {}).get("name", "Candidate")
    company_name = job.get("company") or "the company"
    role_title = job.get("role_title") or "the position"

    chain = COVER_LETTER_PROMPT | llm.with_structured_output(CoverLetter)
    result: CoverLetter = chain.invoke({
        "tailored_resume": json.dumps(resume),
        "job_analysis": json.dumps(job),
        "keyword_strategy": json.dumps(template.get("keyword_strategy", [])),
        "candidate_name": candidate_name,
        "company_name": company_name,
        "role_title": role_title
    })

    print(f"   ✅ Cover letter generated for {role_title} at {company_name}")
    print(f"   📏 Word count: ~{len(result.opening_paragraph.split()) + len(result.body_paragraph.split()) + len(result.closing_paragraph.split())} words")

    return {"cover_letter": result.model_dump()}


def should_generate_cover_letter(state: ResumeState) -> str:
    """Decide whether to generate a cover letter or skip to end."""
    if state.get("generate_cover_letter", False):
        print("   📝 Cover letter generation requested. Proceeding...")
        return "generate"
    else:
        print("   ⏩ Skipping cover letter generation.")
        return "skip"


def mode_router(state: ResumeState) -> str:
    """Route the workflow based on the selected mode after parsing is complete."""
    mode = state.get("mode", "all")
    if mode == "cover-letter":
        print("   📝 Mode: Cover Letter Only — skipping resume optimization pipeline")
        return "cover_letter_only"
    else:
        print(f"   📄 Mode: {mode.title()} — proceeding to template research & ATS optimization")
        return "optimize_resume"


def build_graph() -> StateGraph:
    """Construct the LangGraph workflow with 7 agent nodes, iterative loop, and mode-based routing."""
    graph = StateGraph(ResumeState)

    # Add nodes
    graph.add_node("parse_resume", parse_resume_node)
    graph.add_node("analyze_job", analyze_job_node)
    graph.add_node("research_template", research_template_node)
    graph.add_node("match_ats", match_ats_node)
    graph.add_node("optimize_resume", optimize_resume_node)
    graph.add_node("re_evaluate", re_evaluate_node)
    graph.add_node("generate_cover_letter", generate_cover_letter_node)

    # Parallel fan-out: START → parse_resume AND analyze_job simultaneously
    graph.add_edge(START, "parse_resume")
    graph.add_edge(START, "analyze_job")

    # Fan-in to a mode routing decision
    graph.add_node("mode_decision", lambda state: {})
    graph.add_edge("parse_resume", "mode_decision")
    graph.add_edge("analyze_job", "mode_decision")

    # Route based on mode
    graph.add_conditional_edges(
        "mode_decision",
        mode_router,
        {
            "optimize_resume": "research_template",   # modes: all, resume
            "cover_letter_only": "generate_cover_letter"  # mode: cover-letter
        }
    )

    # Resume optimization pipeline: research → match → optimize → re-evaluate
    graph.add_edge("research_template", "match_ats")
    graph.add_edge("match_ats", "optimize_resume")
    graph.add_edge("optimize_resume", "re_evaluate")

    # Conditional: re-evaluate → (re-optimize OR finalize)
    graph.add_conditional_edges(
        "re_evaluate",
        should_iterate,
        {
            "re_optimize": "optimize_resume",
            "finalize": "cover_letter_decision"
        }
    )

    # Cover letter decision node (after resume optimization)
    graph.add_node("cover_letter_decision", lambda state: {})
    graph.add_conditional_edges(
        "cover_letter_decision",
        should_generate_cover_letter,
        {
            "generate": "generate_cover_letter",
            "skip": END
        }
    )

    # Cover letter → END
    graph.add_edge("generate_cover_letter", END)

    return graph


def run_workflow(resume_path: str, job_text: str, mode: str = "all") -> dict:
    """
    Run the full LangGraph workflow and return results.
    Can be imported and called by the API server.
    
    Args:
        resume_path: Path to resume PDF file
        job_text: Job description text
        mode: "all", "resume", or "cover-letter"
    
    Returns:
        dict with keys: tailored_resume, cover_letter, cover_letter_text, initial_score, final_score, files
    """
    load_dotenv()
    
    generate_cl = mode in ("all", "cover-letter")
    resume_text = extract_text_from_pdf(resume_path)
    
    graph = build_graph()
    app = graph.compile()
    
    final_state = app.invoke({
        "resume_text": resume_text,
        "job_text": job_text,
        "mode": mode,
        "resume_data": {},
        "job_analysis": {},
        "template_analysis": {},
        "initial_match": {},
        "tailored_resume": {},
        "final_match": {},
        "iteration_count": 0,
        "best_score": 0.0,
        "generate_cover_letter": generate_cl,
        "cover_letter": {}
    })
    
    tailored_resume = final_state.get("tailored_resume", {})
    cover_letter_data = final_state.get("cover_letter", {})
    initial_match = final_state.get("initial_match", {})
    final_match = final_state.get("final_match", {})
    
    # Resolve candidate name
    candidate_name = (
        tailored_resume.get("basics", {}).get("name")
        or final_state.get("resume_data", {}).get("name")
        or "Candidate"
    )
    
    output_files = []
    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(output_dir, exist_ok=True)
    
    # Save tailored resume
    if mode != "cover-letter" and tailored_resume:
        resume_json_path = os.path.join(output_dir, "tailored_resume.json")
        with open(resume_json_path, "w", encoding="utf-8") as f:
            json.dump(tailored_resume, f, indent=2)
        output_files.append({"name": "tailored_resume.json", "type": "resume_json", "path": resume_json_path})
        
        # Generate PDF via MCP
        try:
            mcp_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resume-generator-mcp")
            client_script = os.path.join(mcp_dir, "test-client.js")
            subprocess.run(["node", client_script], cwd=mcp_dir, check=True, capture_output=True)
            # Find and rename the generated PDF
            from datetime import datetime
            first_name = candidate_name.split()[0] if candidate_name else "Resume"
            company = final_state.get("job_analysis", {}).get("company") or "Company"
            # Clean names for filename
            first_name = "".join(c for c in first_name if c.isalnum())
            company = "".join(c for c in company if c.isalnum() or c == " ").strip().replace(" ", "")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            new_pdf_name = f"{first_name}_{company}_{timestamp}.pdf"
            
            for f_name in os.listdir(output_dir):
                if f_name.startswith("Tailored-Resume") and f_name.endswith(".pdf"):
                    old_path = os.path.join(output_dir, f_name)
                    new_path = os.path.join(output_dir, new_pdf_name)
                    os.replace(old_path, new_path)
                    output_files.append({"name": new_pdf_name, "type": "resume_pdf", "path": new_path})
                    break
        except Exception as e:
            print(f"⚠ MCP PDF generation failed: {e}")
    
    # Save cover letter
    cover_letter_text = ""
    if cover_letter_data and cover_letter_data.get("opening_paragraph"):
        cover_letter_text = format_cover_letter_text(cover_letter_data, candidate_name)
        
        cl_txt_path = os.path.join(output_dir, "cover_letter.txt")
        with open(cl_txt_path, "w", encoding="utf-8") as f:
            f.write(cover_letter_text)
        output_files.append({"name": "cover_letter.txt", "type": "cover_letter", "path": cl_txt_path})
        
        cl_json_path = os.path.join(output_dir, "cover_letter.json")
        with open(cl_json_path, "w", encoding="utf-8") as f:
            json.dump(cover_letter_data, f, indent=2)
    
    return {
        "tailored_resume": tailored_resume,
        "cover_letter": cover_letter_data,
        "cover_letter_text": cover_letter_text,
        "initial_score": initial_match.get("match_score"),
        "final_score": final_match.get("match_score"),
        "candidate_name": candidate_name,
        "iterations": final_state.get("iteration_count", 0),
        "files": output_files
    }


def format_cover_letter_text(cover_letter_data: dict, candidate_name: str) -> str:
    """Format the cover letter data into a clean, readable text document."""
    recipient = cover_letter_data.get("recipient_name", "Hiring Manager")
    company = cover_letter_data.get("company_name", "")
    role = cover_letter_data.get("role_title", "")

    lines = []
    lines.append(candidate_name)
    lines.append("")
    lines.append(f"Dear {recipient},")
    lines.append("")
    lines.append(cover_letter_data.get("opening_paragraph", ""))
    lines.append("")
    lines.append(cover_letter_data.get("body_paragraph", ""))
    lines.append("")
    lines.append(cover_letter_data.get("closing_paragraph", ""))
    lines.append("")
    lines.append("Sincerely,")
    lines.append(candidate_name)

    return "\n".join(lines)


def main():
    # Force UTF-8 encoding for Windows terminals
    if sys.stdout.encoding.lower() != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8')

    # CLI argument parsing
    parser = argparse.ArgumentParser(description="ATS Resume Tailoring Agent with Cover Letter Generation")
    parser.add_argument("--mode", type=str, choices=["all", "resume", "cover-letter"],
                        default="all",
                        help="Workflow mode: 'all' (resume + cover letter), 'resume' (resume only), 'cover-letter' (cover letter only)")
    parser.add_argument("--resume", type=str, default="input/Narayan_Anantha_Krishnan_SDE_Resume.pdf",
                        help="Path to resume PDF")
    parser.add_argument("--job", type=str, default="input/job.txt",
                        help="Path to job description text file")
    args = parser.parse_args()

    # Resolve flags from mode
    mode = args.mode
    generate_cl = mode in ("all", "cover-letter")

    resume_path = args.resume
    job_path = args.job
    output_path = "output/tailored_resume.json"
    cover_letter_path = "output/cover_letter.txt"
    cover_letter_json_path = "output/cover_letter.json"

    load_dotenv()

    # Validate API keys
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("❌ Error: GEMINI_API_KEY is not set. Please add it to the .env file.")
        sys.exit(1)

    tavily_key = os.environ.get("TAVILY_API_KEY")
    if not tavily_key:
        print("❌ Error: TAVILY_API_KEY is not set. Please add it to the .env file.")
        print("   Get a free key at: https://app.tavily.com")
        sys.exit(1)

    print_header("🚀 Starting Resume ATS Tailoring Agent (LangGraph v2)")
    mode_labels = {"all": "Resume + Cover Letter", "resume": "Resume Only", "cover-letter": "Cover Letter Only"}
    features = f"Mode: {mode_labels[mode]}"
    if mode != "cover-letter":
        features += " | Tavily Template Research | Iterative ATS Scoring | Parallel Execution"
    print(f"   {features}")

    try:
        # Read input files
        print(f"\n📄 Reading Resume: {resume_path}")
        resume_text = extract_text_from_pdf(resume_path)

        print(f"📄 Reading Job Description: {job_path}")
        with open(job_path, "r", encoding="utf-8") as f:
            job_text = f.read().strip()

        # Build and compile the graph
        graph = build_graph()
        app = graph.compile()

        # Run the workflow
        print_header("🔄 Executing LangGraph Workflow")
        final_state = app.invoke({
            "resume_text": resume_text,
            "job_text": job_text,
            "mode": mode,
            "resume_data": {},
            "job_analysis": {},
            "template_analysis": {},
            "initial_match": {},
            "tailored_resume": {},
            "final_match": {},
            "iteration_count": 0,
            "best_score": 0.0,
            "generate_cover_letter": generate_cl,
            "cover_letter": {}
        })

        # Extract results
        initial_match = final_state["initial_match"]
        final_match = final_state["final_match"]
        tailored_resume = final_state["tailored_resume"]
        template_analysis = final_state.get("template_analysis", {})
        iterations = final_state.get("iteration_count", 1)
        cover_letter_data = final_state.get("cover_letter", {})

        # Print resume results (only if resume optimization was performed)
        if mode != "cover-letter":
            # Print summary
            print_header("✅ ATS TAILORING COMPLETE")

            print(f"\n📊 SCORE COMPARISON:")
            print(f"   Initial ATS Score:  {initial_match.get('match_score', 'N/A')}%")
            print(f"   Final ATS Score:    {final_match.get('match_score', 'N/A')}%")
            improvement = final_match.get('match_score', 0) - initial_match.get('match_score', 0)
            print(f"   Improvement:        {'+' if improvement >= 0 else ''}{improvement:.1f}%")
            print(f"   Iterations Used:    {iterations}")

            print(f"\n🔍 TEMPLATE RESEARCH INSIGHTS:")
            print(f"   Section Order: {template_analysis.get('section_order', 'N/A')}")
            print(f"   Bullet Format: {template_analysis.get('bullet_format', 'N/A')}")

            print(f"\n► Matched Skills (After Tailoring): {len(final_match.get('matched_skills', []))}")
            for skill in final_match.get('matched_skills', []):
                print(f"   • {skill}")

            print(f"\n► Still Missing: {len(final_match.get('missing_skills', []))}")
            for skill in final_match.get('missing_skills', []):
                print(f"   • {skill}")

            print("\n► Optimizations Made:")
            for note in tailored_resume.get("optimization_notes", []):
                print(f"   • {note}")

            # Save tailored resume JSON
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(tailored_resume, f, indent=2)
            print(f"\n💾 Tailored resume JSON saved to: {output_path}")
        else:
            print_header("✅ COVER LETTER GENERATION COMPLETE")

        # Save cover letter if generated
        if cover_letter_data and cover_letter_data.get("opening_paragraph"):
            # Resolve candidate name: try tailored resume first, then fall back to parsed resume_data
            candidate_name = (
                tailored_resume.get("basics", {}).get("name")
                or final_state.get("resume_data", {}).get("name")
                or "Candidate"
            )
            cover_letter_text = format_cover_letter_text(cover_letter_data, candidate_name)

            with open(cover_letter_path, "w", encoding="utf-8") as f:
                f.write(cover_letter_text)
            print(f"📝 Cover letter saved to: {cover_letter_path}")

            with open(cover_letter_json_path, "w", encoding="utf-8") as f:
                json.dump(cover_letter_data, f, indent=2)
            print(f"📝 Cover letter JSON saved to: {cover_letter_json_path}")

            # Print cover letter preview
            print_header("📝 COVER LETTER PREVIEW")
            print(cover_letter_text)

        # Generate PDF via MCP (only in resume modes)
        if mode != "cover-letter":
            print("\n🤖 Invoking MCP Server to Generate Resume PDF...")
            mcp_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resume-generator-mcp")
            client_script = os.path.join(mcp_dir, "test-client.js")

            try:
                subprocess.run(
                    ["node", client_script],
                    cwd=mcp_dir,
                    check=True
                )
            except subprocess.CalledProcessError as e:
                print(f"❌ Failed to invoke MCP server. Is Node.js installed? Error: {e}")

    except Exception as e:
        print(f"\n❌ Critical Error: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
