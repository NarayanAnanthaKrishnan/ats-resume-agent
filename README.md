# Resume Tailoring Agent MVP

An automated agentic system built with LangGraph and Google's Gemini LLM that tailors your resume for specific job descriptions. It maximizes your ATS match score by intelligently reframing your experience without hallucinating or inventing false information.

## Core Value Proposition
Transform a 40-minute manual resume tailoring process into a 1-minute automated job. Improve your interview callback rates and save hours of time while maintaining 100% truthfulness.

## Architecture
This tool uses a linear LangGraph `StateGraph` consisting of 5 nodes:
1. **Resume Parser**: Extracts structured data from your PDF resume using `gemini-3-flash-preview`.
2. **Job Description Analyzer**: Extracts required skills, responsibilities, and keywords using `gemini-3-flash-preview`.
3. **Resume-Job Matcher**: Calculates a realistic match score (0-100) and identifies gaps using `gemini-3.1-pro-preview`.
4. **Resume Optimizer**: Rewrites the professional summary and experience bullets to incorporate job keywords without falsifying history using `gemini-3.1-pro-preview`.
5. **Resume Formatter**: Formats the optimized content into a clean, ATS-compliant plain text layout using `gemini-3-flash-preview`.

By leveraging `gemini-3-flash-preview` for simple extraction and formatting, and `gemini-3.1-pro-preview` for complex reasoning, the cost per run is kept low while maintaining high quality.

## Setup Instructions

1. **Clone or Download the Repository**
2. **Create a Python Virtual Environment**:
   ```bash
   python -m venv venv
   # On Windows:
   .\venv\Scripts\activate
   # On Linux/Mac:
   source venv/bin/activate
   ```
3. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
4. **Set your Gemini API Key**:
   Create a `.env` file in the root directory and add your key:
   ```env
   GEMINI_API_KEY=your_api_key_here
   ```

## Usage

Basic usage requires path to your original resume (PDF), the target job description (TXT), and the desired output path (TXT).

```bash
python main.py --resume path/to/my_resume.pdf --job path/to/job_posting.txt --output tailored_resume.txt
```

### Advanced Usage (Verbose)
To see detailed processing steps and save a JSON file containing the full structured LLM response (including all extracted data, match gaps, and optimization reasoning), use the `--verbose` flag:

```bash
python main.py --resume tests/sample_resume.pdf --job tests/sample_job.txt --output tests/tailored_resume.txt --verbose
```

### Expected Output
The script will output the following to the terminal:
- Extracted match score (0-100%)
- Matched skills and Missing skills
- Key strengths for the role
- Explanations of optimizations made
- The final tailored resume is saved to your specified `--output` file.

## Troubleshooting

- **"GEMINI_API_KEY environment variable is not set"**: Ensure you have added your API key to the `.env` file in the project directory before running `python main.py`.
- **UnicodeEncodeError**: On Windows, some terminal encoding might struggle with emojis. Run `chcp 65001` or set `PYTHONIOENCODING=utf-8` if you experience print errors.
- **PDF Extraction Failed**: Some PDFs (like scanned images) do not contain text. Ensure your resume is a standard text-based PDF.
- **Cost / Rate Limits**: The tool uses Gemini models. Ensure your Google AI Studio account has sufficient quota. The Flash model is extremely cheap and handles the bulk of the token context.

## Cost Estimates
- **gemini-3-flash-preview**: Extremely cheap per 1M input tokens. Used for Parsing, Analyzing, Formatting.
- **gemini-3.1-pro-preview**: ~ $3.50 / 1M input tokens. Used for Matching and Optimizing.
- **Total Cost per Resume**: ~$0.05 to $0.10 depending on resume length.

## Limitations & Future Improvements
- Currently outputs Plain Text only (ATS systems parse text perfectly, but a PDF generation feature could be added).
- Linear LangGraph execution. Future versions could include conditional edges to retry nodes if validation fails.
- Batch processing multiple jobs simultaneously is not yet supported.
