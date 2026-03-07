"use client";

import { useState } from "react";

const API_BASE = "http://localhost:8000";

interface Basics {
    name: string;
    email?: string;
    phone?: string;
    location?: { address?: string };
    summary?: string;
    profiles?: { network: string; url: string }[];
}

interface WorkEntry {
    company?: string;
    position?: string;
    startDate?: string;
    endDate?: string;
    highlights: string[];
}

interface SkillEntry {
    name?: string;
    keywords: string[];
}

interface EducationEntry {
    institution?: string;
    area?: string;
    studyType?: string;
    startDate?: string;
    endDate?: string;
    gpa?: string;
    courses?: string[];
}

interface ProjectEntry {
    name?: string;
    description?: string;
    url?: string;
    keywords: string[];
}

interface ResumeData {
    basics: Basics;
    work: WorkEntry[];
    skills: SkillEntry[];
    education: EducationEntry[];
    projects: ProjectEntry[];
    [key: string]: unknown;
}

interface ResumeEditorProps {
    data: ResumeData;
    onClose: () => void;
}

export default function ResumeEditor({ data, onClose }: ResumeEditorProps) {
    const [resume, setResume] = useState<ResumeData>(JSON.parse(JSON.stringify(data)));
    const [regenerating, setRegenerating] = useState(false);
    const [downloadUrl, setDownloadUrl] = useState<string | null>(null);

    // ─── Field updaters ───
    const updateBasics = (field: keyof Basics, value: string) => {
        setResume((prev) => ({
            ...prev,
            basics: { ...prev.basics, [field]: value },
        }));
    };

    const updateSummary = (value: string) => {
        setResume((prev) => ({
            ...prev,
            basics: { ...prev.basics, summary: value },
        }));
    };

    const updateWorkHighlight = (workIdx: number, hlIdx: number, value: string) => {
        setResume((prev) => {
            const work = [...prev.work];
            const highlights = [...work[workIdx].highlights];
            highlights[hlIdx] = value;
            work[workIdx] = { ...work[workIdx], highlights };
            return { ...prev, work };
        });
    };

    const deleteWorkHighlight = (workIdx: number, hlIdx: number) => {
        setResume((prev) => {
            const work = [...prev.work];
            const highlights = work[workIdx].highlights.filter((_, i) => i !== hlIdx);
            work[workIdx] = { ...work[workIdx], highlights };
            return { ...prev, work };
        });
    };

    const addWorkHighlight = (workIdx: number) => {
        setResume((prev) => {
            const work = [...prev.work];
            work[workIdx] = { ...work[workIdx], highlights: [...work[workIdx].highlights, ""] };
            return { ...prev, work };
        });
    };

    const updateSkillKeywords = (skillIdx: number, value: string) => {
        setResume((prev) => {
            const skills = [...prev.skills];
            skills[skillIdx] = { ...skills[skillIdx], keywords: value.split(",").map((s) => s.trim()) };
            return { ...prev, skills };
        });
    };

    const updateProjectDescription = (projIdx: number, value: string) => {
        setResume((prev) => {
            const projects = [...prev.projects];
            projects[projIdx] = { ...projects[projIdx], description: value };
            return { ...prev, projects };
        });
    };

    const updateProjectKeywords = (projIdx: number, value: string) => {
        setResume((prev) => {
            const projects = [...prev.projects];
            projects[projIdx] = { ...projects[projIdx], keywords: value.split(",").map((s) => s.trim()) };
            return { ...prev, projects };
        });
    };

    // ─── Regenerate PDF ───
    const handleRegenerate = async () => {
        setRegenerating(true);
        setDownloadUrl(null);
        try {
            const res = await fetch(`${API_BASE}/api/regenerate`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(resume),
            });
            if (!res.ok) {
                const err = await res.json();
                throw new Error(err.detail || "Regeneration failed");
            }
            const result = await res.json();
            if (result.pdf_url) {
                setDownloadUrl(`${API_BASE}${result.pdf_url}`);
            }
        } catch (err) {
            console.error("Regeneration error:", err);
        } finally {
            setRegenerating(false);
        }
    };

    return (
        <div className="rounded-xl border border-zinc-700/50 bg-zinc-900/50 overflow-hidden">
            {/* Header */}
            <div className="flex items-center justify-between px-6 py-4 border-b border-zinc-800 bg-zinc-900/80">
                <div>
                    <h3 className="text-sm font-semibold text-zinc-200">📝 Resume Editor</h3>
                    <p className="text-[10px] text-zinc-500 mt-0.5">Edit any field below, then regenerate the PDF</p>
                </div>
                <div className="flex items-center gap-2">
                    {downloadUrl && (
                        <a
                            href={downloadUrl}
                            download
                            className="px-3 py-1.5 text-xs rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white transition-colors font-medium"
                        >
                            ↓ Download PDF
                        </a>
                    )}
                    <button
                        onClick={handleRegenerate}
                        disabled={regenerating}
                        className={`px-3 py-1.5 text-xs rounded-lg font-medium transition-colors
              ${regenerating
                                ? "bg-zinc-700 text-zinc-400 cursor-not-allowed"
                                : "bg-blue-600 hover:bg-blue-500 text-white"
                            }`}
                    >
                        {regenerating ? "Regenerating..." : "Regenerate PDF"}
                    </button>
                    <button
                        onClick={onClose}
                        className="px-2 py-1.5 text-xs rounded-lg border border-zinc-700 text-zinc-400 hover:text-zinc-200 hover:border-zinc-500 transition-colors"
                    >
                        ✕
                    </button>
                </div>
            </div>

            <div className="max-h-[70vh] overflow-y-auto px-6 py-5 space-y-6">
                {/* ─── Basics ─── */}
                <section>
                    <h4 className="text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-3">Contact</h4>
                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="text-[10px] text-zinc-500 block mb-1">Name</label>
                            <input
                                value={resume.basics.name || ""}
                                onChange={(e) => updateBasics("name", e.target.value)}
                                className="w-full px-3 py-2 rounded-lg border border-zinc-700 bg-zinc-800/50 text-sm text-zinc-200 focus:outline-none focus:ring-1 focus:ring-blue-500/40"
                            />
                        </div>
                        <div>
                            <label className="text-[10px] text-zinc-500 block mb-1">Email</label>
                            <input
                                value={resume.basics.email || ""}
                                onChange={(e) => updateBasics("email", e.target.value)}
                                className="w-full px-3 py-2 rounded-lg border border-zinc-700 bg-zinc-800/50 text-sm text-zinc-200 focus:outline-none focus:ring-1 focus:ring-blue-500/40"
                            />
                        </div>
                        <div>
                            <label className="text-[10px] text-zinc-500 block mb-1">Phone</label>
                            <input
                                value={resume.basics.phone || ""}
                                onChange={(e) => updateBasics("phone", e.target.value)}
                                className="w-full px-3 py-2 rounded-lg border border-zinc-700 bg-zinc-800/50 text-sm text-zinc-200 focus:outline-none focus:ring-1 focus:ring-blue-500/40"
                            />
                        </div>
                    </div>
                </section>

                {/* ─── Summary ─── */}
                <section>
                    <h4 className="text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-3">Professional Summary</h4>
                    <textarea
                        value={resume.basics.summary || ""}
                        onChange={(e) => updateSummary(e.target.value)}
                        rows={3}
                        className="w-full px-3 py-2 rounded-lg border border-zinc-700 bg-zinc-800/50 text-sm text-zinc-200 focus:outline-none focus:ring-1 focus:ring-blue-500/40 resize-y"
                    />
                </section>

                {/* ─── Skills ─── */}
                <section>
                    <h4 className="text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-3">Technical Skills</h4>
                    <div className="space-y-3">
                        {resume.skills.map((skill, sIdx) => (
                            <div key={sIdx}>
                                <label className="text-[10px] text-zinc-500 block mb-1">{skill.name || `Skill Group ${sIdx + 1}`}</label>
                                <input
                                    value={skill.keywords.join(", ")}
                                    onChange={(e) => updateSkillKeywords(sIdx, e.target.value)}
                                    className="w-full px-3 py-2 rounded-lg border border-zinc-700 bg-zinc-800/50 text-sm text-zinc-200 focus:outline-none focus:ring-1 focus:ring-blue-500/40"
                                    placeholder="Comma-separated skills"
                                />
                            </div>
                        ))}
                    </div>
                </section>

                {/* ─── Experience ─── */}
                <section>
                    <h4 className="text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-3">Professional Experience</h4>
                    <div className="space-y-5">
                        {resume.work.map((job, wIdx) => (
                            <div key={wIdx} className="rounded-lg border border-zinc-800 p-4 bg-zinc-900/30">
                                <div className="flex items-center justify-between mb-2">
                                    <div>
                                        <p className="text-sm font-medium text-zinc-300">{job.position}</p>
                                        <p className="text-xs text-zinc-500">
                                            {job.company} • {job.startDate} – {job.endDate || "Present"}
                                        </p>
                                    </div>
                                </div>
                                <div className="space-y-2 mt-3">
                                    {job.highlights.map((hl, hlIdx) => (
                                        <div key={hlIdx} className="flex items-start gap-2 group">
                                            <span className="text-zinc-600 mt-2.5 text-[10px]">•</span>
                                            <textarea
                                                value={hl}
                                                onChange={(e) => updateWorkHighlight(wIdx, hlIdx, e.target.value)}
                                                rows={2}
                                                className="flex-1 px-3 py-2 rounded-lg border border-zinc-700/50 bg-zinc-800/30 text-xs text-zinc-300 focus:outline-none focus:ring-1 focus:ring-blue-500/40 resize-y"
                                            />
                                            <button
                                                onClick={() => deleteWorkHighlight(wIdx, hlIdx)}
                                                className="text-zinc-600 hover:text-red-400 transition-colors mt-2 opacity-0 group-hover:opacity-100 text-xs"
                                                title="Remove bullet"
                                            >
                                                🗑
                                            </button>
                                        </div>
                                    ))}
                                    <button
                                        onClick={() => addWorkHighlight(wIdx)}
                                        className="text-[10px] text-blue-400 hover:text-blue-300 transition-colors mt-1"
                                    >
                                        + Add bullet point
                                    </button>
                                </div>
                            </div>
                        ))}
                    </div>
                </section>

                {/* ─── Education ─── */}
                <section>
                    <h4 className="text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-3">Education</h4>
                    <div className="space-y-3">
                        {resume.education.map((edu, eIdx) => (
                            <div key={eIdx} className="rounded-lg border border-zinc-800 p-4 bg-zinc-900/30">
                                <p className="text-sm font-medium text-zinc-300">{edu.studyType} in {edu.area}</p>
                                <p className="text-xs text-zinc-500">
                                    {edu.institution} • {edu.startDate} – {edu.endDate || "Present"}
                                    {edu.gpa ? ` • GPA: ${edu.gpa}` : ""}
                                </p>
                            </div>
                        ))}
                    </div>
                </section>

                {/* ─── Projects ─── */}
                {resume.projects && resume.projects.length > 0 && (
                    <section>
                        <h4 className="text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-3">Projects</h4>
                        <div className="space-y-4">
                            {resume.projects.map((proj, pIdx) => (
                                <div key={pIdx} className="rounded-lg border border-zinc-800 p-4 bg-zinc-900/30">
                                    <p className="text-sm font-medium text-zinc-300 mb-2">{proj.name}</p>
                                    <textarea
                                        value={proj.description || ""}
                                        onChange={(e) => updateProjectDescription(pIdx, e.target.value)}
                                        rows={2}
                                        className="w-full px-3 py-2 rounded-lg border border-zinc-700/50 bg-zinc-800/30 text-xs text-zinc-300 focus:outline-none focus:ring-1 focus:ring-blue-500/40 resize-y mb-2"
                                        placeholder="Project description"
                                    />
                                    <input
                                        value={proj.keywords.join(", ")}
                                        onChange={(e) => updateProjectKeywords(pIdx, e.target.value)}
                                        className="w-full px-3 py-2 rounded-lg border border-zinc-700/50 bg-zinc-800/30 text-xs text-zinc-300 focus:outline-none focus:ring-1 focus:ring-blue-500/40"
                                        placeholder="Technologies (comma-separated)"
                                    />
                                </div>
                            ))}
                        </div>
                    </section>
                )}
            </div>
        </div>
    );
}
