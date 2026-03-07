"use client";

import { useState, useRef, useCallback } from "react";
import ResumeEditor from "./components/ResumeEditor";

const API_BASE = "http://localhost:8000";

type Mode = "all" | "resume" | "cover-letter";

interface OutputFile {
  name: string;
  type: string;
  url: string;
}

interface GenerateResult {
  success: boolean;
  candidate_name: string;
  initial_score: number | null;
  final_score: number | null;
  iterations: number;
  cover_letter_text: string;
  tailored_resume: Record<string, unknown> | null;
  files: OutputFile[];
}

export default function Home() {
  const [file, setFile] = useState<File | null>(null);
  const [jobDescription, setJobDescription] = useState("");
  const [mode, setMode] = useState<Mode>("all");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<GenerateResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleDrag = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") setDragActive(true);
    else if (e.type === "dragleave") setDragActive(false);
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files?.[0]) {
      const dropped = e.dataTransfer.files[0];
      if (dropped.type === "application/pdf") setFile(dropped);
      else setError("Please upload a PDF file");
    }
  }, []);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.[0]) setFile(e.target.files[0]);
  };

  const handleGenerate = async () => {
    if (!file) return setError("Please upload your resume PDF");
    if (!jobDescription.trim()) return setError("Please paste the job description");

    setLoading(true);
    setError(null);
    setResult(null);
    setShowEditor(false);

    const formData = new FormData();
    formData.append("resume", file);
    formData.append("job_description", jobDescription);
    formData.append("mode", mode);

    try {
      const res = await fetch(`${API_BASE}/api/generate`, {
        method: "POST",
        body: formData,
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Generation failed");
      }

      const data: GenerateResult = await res.json();
      setResult(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  };

  const modeOptions: { value: Mode; label: string; icon: string; desc: string }[] = [
    { value: "all", label: "Resume + Cover Letter", icon: "📄✉️", desc: "Full package" },
    { value: "resume", label: "Resume Only", icon: "📄", desc: "ATS-optimized resume" },
    { value: "cover-letter", label: "Cover Letter Only", icon: "✉️", desc: "Fast generation" },
  ];

  return (
    <main className="min-h-screen flex flex-col items-center px-4 py-12">
      {/* Header */}
      <div className="text-center mb-10">
        <h1 className="text-4xl font-bold tracking-tight bg-gradient-to-r from-blue-400 to-violet-400 bg-clip-text text-transparent">
          ATS Resume Tailorer
        </h1>
        <p className="mt-2 text-zinc-400 text-sm">
          Upload your resume • Paste the JD • Get ATS-optimized documents
        </p>
      </div>

      <div className="w-full max-w-2xl space-y-6">
        {/* Resume Upload */}
        <div>
          <label className="block text-sm font-medium text-zinc-300 mb-2">Resume (PDF)</label>
          <div
            onDragEnter={handleDrag}
            onDragLeave={handleDrag}
            onDragOver={handleDrag}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-all duration-200
              ${dragActive
                ? "border-blue-400 bg-blue-400/5"
                : file
                  ? "border-emerald-500/50 bg-emerald-500/5"
                  : "border-zinc-700 hover:border-zinc-500 bg-zinc-900/50"
              }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf"
              onChange={handleFileChange}
              className="hidden"
            />
            {file ? (
              <div className="flex items-center justify-center gap-3">
                <span className="text-2xl">✅</span>
                <div>
                  <p className="text-emerald-400 font-medium">{file.name}</p>
                  <p className="text-zinc-500 text-xs">{(file.size / 1024).toFixed(1)} KB • Click to change</p>
                </div>
              </div>
            ) : (
              <div>
                <p className="text-3xl mb-2">📎</p>
                <p className="text-zinc-400">Drop your resume PDF here or <span className="text-blue-400 underline">browse</span></p>
              </div>
            )}
          </div>
        </div>

        {/* Job Description */}
        <div>
          <label className="block text-sm font-medium text-zinc-300 mb-2">Job Description</label>
          <textarea
            value={jobDescription}
            onChange={(e) => setJobDescription(e.target.value)}
            placeholder="Paste the full job description here..."
            rows={8}
            className="w-full rounded-xl border border-zinc-700 bg-zinc-900/50 px-4 py-3 text-sm text-zinc-200 placeholder-zinc-600 focus:outline-none focus:ring-2 focus:ring-blue-500/40 focus:border-transparent resize-y transition-all"
          />
        </div>

        {/* Mode Selection */}
        <div>
          <label className="block text-sm font-medium text-zinc-300 mb-2">What do you need?</label>
          <div className="grid grid-cols-3 gap-3">
            {modeOptions.map((opt) => (
              <button
                key={opt.value}
                onClick={() => setMode(opt.value)}
                className={`rounded-xl p-4 text-center transition-all duration-200 border
                  ${mode === opt.value
                    ? "border-blue-500 bg-blue-500/10 ring-1 ring-blue-500/30"
                    : "border-zinc-700/50 bg-zinc-900/30 hover:border-zinc-600 hover:bg-zinc-800/50"
                  }`}
              >
                <span className="text-2xl block mb-1">{opt.icon}</span>
                <span className={`text-xs font-medium block ${mode === opt.value ? "text-blue-300" : "text-zinc-400"}`}>
                  {opt.label}
                </span>
                <span className="text-[10px] text-zinc-600 block mt-0.5">{opt.desc}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Generate Button */}
        <button
          onClick={handleGenerate}
          disabled={loading || !file || !jobDescription.trim()}
          className={`w-full py-3.5 rounded-xl font-semibold text-sm tracking-wide transition-all duration-200
            ${loading || !file || !jobDescription.trim()
              ? "bg-zinc-800 text-zinc-500 cursor-not-allowed"
              : "bg-gradient-to-r from-blue-600 to-violet-600 hover:from-blue-500 hover:to-violet-500 text-white shadow-lg shadow-blue-500/20 hover:shadow-blue-500/30"
            }`}
        >
          {loading ? (
            <span className="flex items-center justify-center gap-2">
              <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              Generating... (this takes 1-3 minutes)
            </span>
          ) : (
            "Generate"
          )}
        </button>

        {/* Error */}
        {error && (
          <div className="rounded-xl border border-red-500/30 bg-red-500/5 px-4 py-3 text-sm text-red-400">
            ❌ {error}
          </div>
        )}

        {/* Results */}
        {result && (
          <div className="space-y-4">
            <div className="rounded-xl border border-zinc-700/50 bg-zinc-900/50 overflow-hidden">
              {/* Score Summary */}
              {result.initial_score != null && result.final_score != null && (
                <div className="px-6 py-4 border-b border-zinc-800">
                  <h3 className="text-sm font-semibold text-zinc-300 mb-3">ATS Score</h3>
                  <div className="flex items-center gap-4">
                    <div className="text-center">
                      <p className="text-2xl font-bold text-zinc-500">{result.initial_score}%</p>
                      <p className="text-[10px] text-zinc-600 uppercase tracking-wider">Before</p>
                    </div>
                    <span className="text-zinc-600 text-xl">→</span>
                    <div className="text-center">
                      <p className="text-2xl font-bold text-emerald-400">{result.final_score}%</p>
                      <p className="text-[10px] text-zinc-600 uppercase tracking-wider">After</p>
                    </div>
                    <div className="ml-auto text-right">
                      <p className="text-lg font-semibold text-emerald-400">
                        +{(result.final_score - result.initial_score).toFixed(1)}%
                      </p>
                      <p className="text-[10px] text-zinc-600">{result.iterations} iteration{result.iterations !== 1 ? "s" : ""}</p>
                    </div>
                  </div>
                </div>
              )}

              {/* Download Links + Edit Button */}
              <div className="px-6 py-4">
                <h3 className="text-sm font-semibold text-zinc-300 mb-3">Download Your Documents</h3>
                <div className="space-y-2">
                  {result.files.filter((f) => f.type !== "resume_json").map((f) => (
                    <a
                      key={f.name}
                      href={`${API_BASE}${f.url}`}
                      download
                      className="flex items-center gap-3 rounded-lg border border-zinc-700/50 px-4 py-3 hover:bg-zinc-800/50 hover:border-zinc-600 transition-all group"
                    >
                      <span className="text-xl">
                        {f.type === "resume_pdf" ? "📄" : f.type === "cover_letter" ? "✉️" : "📋"}
                      </span>
                      <div className="flex-1">
                        <p className="text-sm font-medium text-zinc-300 group-hover:text-blue-300 transition-colors">{f.name}</p>
                        <p className="text-[10px] text-zinc-600">
                          {f.type === "resume_pdf" ? "Tailored Resume PDF" : f.type === "cover_letter" ? "Cover Letter" : "Document"}
                        </p>
                      </div>
                      <span className="text-zinc-600 group-hover:text-blue-400 transition-colors text-sm">↓</span>
                    </a>
                  ))}
                </div>

                {/* Edit Resume Button */}
                {result.tailored_resume && !showEditor && (
                  <button
                    onClick={() => setShowEditor(true)}
                    className="mt-3 w-full py-2.5 rounded-lg border border-zinc-700/50 text-sm text-zinc-400 hover:text-blue-300 hover:border-blue-500/30 hover:bg-blue-500/5 transition-all flex items-center justify-center gap-2"
                  >
                    ✏️ Edit Resume & Regenerate PDF
                  </button>
                )}
              </div>

              {/* Cover Letter Preview */}
              {result.cover_letter_text && (
                <div className="px-6 py-4 border-t border-zinc-800">
                  <h3 className="text-sm font-semibold text-zinc-300 mb-3">Cover Letter Preview</h3>
                  <pre className="text-xs text-zinc-400 whitespace-pre-wrap font-sans leading-relaxed bg-zinc-900/50 rounded-lg p-4 border border-zinc-800/50">
                    {result.cover_letter_text}
                  </pre>
                </div>
              )}
            </div>

            {/* Resume Editor */}
            {showEditor && result.tailored_resume && (
              <ResumeEditor
                data={result.tailored_resume as Parameters<typeof ResumeEditor>[0]["data"]}
                onClose={() => setShowEditor(false)}
              />
            )}
          </div>
        )}
      </div>

      {/* Footer */}
      <p className="mt-12 text-zinc-700 text-xs">
        Powered by LangGraph + Gemini + Tavily
      </p>
    </main>
  );
}
