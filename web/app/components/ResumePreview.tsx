"use client";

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

interface AwardEntry {
    title?: string;
    summary?: string;
}

export interface ResumeData {
    basics: Basics;
    work: WorkEntry[];
    skills: SkillEntry[];
    education: EducationEntry[];
    projects: ProjectEntry[];
    awards?: AwardEntry[];
    [key: string]: unknown;
}

interface ResumePreviewProps {
    data: ResumeData;
}

export default function ResumePreview({ data }: ResumePreviewProps) {
    const { basics, work, skills, education, projects, awards } = data;

    return (
        <div className="rounded-xl border border-zinc-700/50 bg-white text-zinc-900 overflow-hidden shadow-xl">
            {/* Resume-style rendering */}
            <div className="px-8 py-6 max-h-[75vh] overflow-y-auto text-[13px] leading-relaxed">
                {/* Header / Name */}
                <div className="text-center border-b border-zinc-300 pb-3 mb-4">
                    <h2 className="text-xl font-bold text-zinc-900 tracking-wide">{basics.name}</h2>
                    <div className="flex items-center justify-center gap-3 mt-1 text-[11px] text-zinc-600 flex-wrap">
                        {basics.email && <span>{basics.email}</span>}
                        {basics.phone && <span>• {basics.phone}</span>}
                        {basics.location?.address && <span>• {basics.location.address}</span>}
                        {basics.profiles?.map((p, i) => (
                            <span key={i}>• <a href={p.url} className="text-blue-600 hover:underline" target="_blank" rel="noreferrer">{p.network}</a></span>
                        ))}
                    </div>
                </div>

                {/* Summary */}
                {basics.summary && (
                    <section className="mb-4">
                        <h3 className="text-[11px] font-bold uppercase tracking-widest text-zinc-500 border-b border-zinc-200 pb-1 mb-2">Professional Summary</h3>
                        <p className="text-zinc-700">{basics.summary}</p>
                    </section>
                )}

                {/* Skills */}
                {skills && skills.length > 0 && (
                    <section className="mb-4">
                        <h3 className="text-[11px] font-bold uppercase tracking-widest text-zinc-500 border-b border-zinc-200 pb-1 mb-2">Technical Skills</h3>
                        <div className="space-y-1">
                            {skills.map((s, i) => (
                                <p key={i}>
                                    {s.name && <span className="font-semibold">{s.name}: </span>}
                                    <span className="text-zinc-700">{s.keywords.join(", ")}</span>
                                </p>
                            ))}
                        </div>
                    </section>
                )}

                {/* Experience */}
                {work && work.length > 0 && (
                    <section className="mb-4">
                        <h3 className="text-[11px] font-bold uppercase tracking-widest text-zinc-500 border-b border-zinc-200 pb-1 mb-2">Professional Experience</h3>
                        <div className="space-y-3">
                            {work.map((job, i) => (
                                <div key={i}>
                                    <div className="flex items-baseline justify-between">
                                        <p className="font-semibold">{job.position}</p>
                                        <p className="text-[11px] text-zinc-500">{job.startDate} – {job.endDate || "Present"}</p>
                                    </div>
                                    <p className="text-[11px] text-zinc-500 italic">{job.company}</p>
                                    <ul className="mt-1 space-y-0.5 list-disc list-outside ml-4">
                                        {job.highlights.map((hl, j) => (
                                            <li key={j} className="text-zinc-700">{hl}</li>
                                        ))}
                                    </ul>
                                </div>
                            ))}
                        </div>
                    </section>
                )}

                {/* Education */}
                {education && education.length > 0 && (
                    <section className="mb-4">
                        <h3 className="text-[11px] font-bold uppercase tracking-widest text-zinc-500 border-b border-zinc-200 pb-1 mb-2">Education</h3>
                        <div className="space-y-2">
                            {education.map((edu, i) => (
                                <div key={i}>
                                    <div className="flex items-baseline justify-between">
                                        <p className="font-semibold">{edu.studyType} in {edu.area}</p>
                                        <p className="text-[11px] text-zinc-500">{edu.startDate} – {edu.endDate || "Present"}</p>
                                    </div>
                                    <p className="text-[11px] text-zinc-500 italic">
                                        {edu.institution}{edu.gpa ? ` • GPA: ${edu.gpa}` : ""}
                                    </p>
                                </div>
                            ))}
                        </div>
                    </section>
                )}

                {/* Projects */}
                {projects && projects.length > 0 && (
                    <section className="mb-4">
                        <h3 className="text-[11px] font-bold uppercase tracking-widest text-zinc-500 border-b border-zinc-200 pb-1 mb-2">Projects</h3>
                        <div className="space-y-2">
                            {projects.map((proj, i) => (
                                <div key={i}>
                                    <p className="font-semibold">{proj.name}</p>
                                    {proj.description && <p className="text-zinc-700">{proj.description}</p>}
                                    {proj.keywords && proj.keywords.length > 0 && (
                                        <p className="text-[11px] text-zinc-500">Technologies: {proj.keywords.join(", ")}</p>
                                    )}
                                </div>
                            ))}
                        </div>
                    </section>
                )}

                {/* Awards / Extracurriculars */}
                {awards && awards.length > 0 && (
                    <section className="mb-2">
                        <h3 className="text-[11px] font-bold uppercase tracking-widest text-zinc-500 border-b border-zinc-200 pb-1 mb-2">Extracurricular Activities</h3>
                        <ul className="list-disc list-outside ml-4 space-y-0.5">
                            {awards.map((a, i) => (
                                <li key={i} className="text-zinc-700">{a.title || a.summary}</li>
                            ))}
                        </ul>
                    </section>
                )}
            </div>
        </div>
    );
}
