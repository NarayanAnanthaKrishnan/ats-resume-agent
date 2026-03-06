#!/usr/bin/env node

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
    CallToolRequestSchema,
    ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import fetch from "node-fetch";
import fs from "fs/promises";
import path from "path";

import { fileURLToPath } from "url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Configuration
const RESUME_ENDPOINT = "https://latexresu.me/api/generate/resume";
// Output to the parent /output directory
const OUTPUT_DIR = path.resolve(__dirname, "..", "output");

class ResumeGeneratorServer {
    constructor() {
        this.server = new Server(
            {
                name: "resume-generator",
                version: "0.1.0",
            },
            {
                capabilities: {
                    tools: {},
                },
            }
        );

        this.setupToolHandlers();

        // Error handling
        this.server.onerror = (error) => console.error("[MCP Error]", error);
        process.on("SIGINT", async () => {
            await this.server.close();
            process.exit(0);
        });
    }

    setupToolHandlers() {
        this.server.setRequestHandler(ListToolsRequestSchema, async () => ({
            tools: [
                {
                    name: "generate_resume",
                    description:
                        "Generate a resume PDF using the LaTeX Resume API. Provide resume data and get a professionally formatted PDF. Can save to custom folders within the generated-resumes directory.",
                    inputSchema: {
                        type: "object",
                        properties: {
                            resumeData: {
                                type: "object",
                                description: "Complete resume data object",
                            },
                            filename: {
                                type: "string",
                                description: "Optional filename for the saved PDF (without extension)",
                                default: "resume",
                            },
                            folderPath: {
                                type: "string",
                                description: "Optional folder path within the generated-resumes directory.",
                            },
                        },
                        required: ["resumeData"],
                    },
                },
            ],
        }));

        this.server.setRequestHandler(CallToolRequestSchema, async (request) => {
            switch (request.params.name) {
                case "generate_resume":
                    return await this.generateResume(request.params.arguments);
                default:
                    throw new Error(`Unknown tool: ${request.params.name}`);
            }
        });
    }

    sanitizePath(inputPath) {
        if (!inputPath) return "";
        const normalizedPath = path.normalize(inputPath);
        let sanitized = normalizedPath.replace(/^[\/\\\.]+/, "");
        sanitized = sanitized.replace(/\.\./g, "");
        sanitized = sanitized.replace(/[<>:"|?*]/g, "_");
        return sanitized;
    }

    async generateResume(args) {
        try {
            const { resumeData, filename = "resume" } = args;

            // Apply resumeData FIRST, then enforce our layout control AFTER
            const completeResumeData = {
                // Defaults that resumeData can override
                basics: {
                    email: "",
                    phone: "",
                    website: "",
                    location: { address: "" },
                    name: "",
                },
                work: [],
                skills: [],
                projects: [],
                education: [],
                awards: [],
                // Spread user data (overrides defaults above)
                ...resumeData,
                // FORCE these after spread — server always controls layout
                selectedTemplate: 1,
                headings: {
                    awards: resumeData.headings?.awards || "Extracurricular Activities",
                    work: resumeData.headings?.work || "Professional Experience",
                    education: resumeData.headings?.education || "Education",
                    skills: resumeData.headings?.skills || "Technical Skills",
                    projects: resumeData.headings?.projects || "Technical Projects",
                },
                sections: [
                    "templates",
                    "profile",
                    "skills",
                    "work",
                    "education",
                    "projects",
                    "awards",
                ],
            };

            // Determine the output directory
            let outputDir = OUTPUT_DIR;

            // Ensure output directory exists
            await fs.mkdir(outputDir, { recursive: true });

            const response = await fetch(RESUME_ENDPOINT, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                },
                body: JSON.stringify(completeResumeData),
            });

            if (!response.ok) {
                const errorText = await response.text();
                throw new Error(
                    `Resume API responded with status: ${response.status} ${response.statusText}. Response: ${errorText}`
                );
            }

            // Check if response is actually a PDF
            const contentType = response.headers.get("content-type");
            if (!contentType || !contentType.includes("application/pdf")) {
                const text = await response.text();
                throw new Error(`Expected PDF response but got: ${contentType}. Response: ${text.substring(0, 500)}...`);
            }

            // Save PDF to file
            const timestamp = new Date().toISOString().replace(/[:.]/g, "-").split("T")[0];
            const pdfFilename = `${filename}-${timestamp}.pdf`;
            const filePath = path.join(outputDir, pdfFilename);

            const arrayBuffer = await response.arrayBuffer();
            const buffer = Buffer.from(arrayBuffer);
            await fs.writeFile(filePath, buffer);

            const fullPath = path.resolve(filePath);
            const relativePath = path.relative(OUTPUT_DIR, filePath);

            return {
                content: [
                    {
                        type: "text",
                        text:
                            `✅ Resume generated successfully!\n\n` +
                            `📄 **File saved to:** ${relativePath}\n` +
                            `📍 **Full path:** ${fullPath}\n` +
                            `📏 **File size:** ${(buffer.length / 1024).toFixed(2)} KB\n` +
                            `🎨 **Template used:** #${completeResumeData.selectedTemplate}\n` +
                            `👤 **Resume for:** ${completeResumeData.basics.name || "Unknown"}\n\n` +
                            `The resume PDF is ready to use!`,
                    },
                ],
            };
        } catch (error) {
            return {
                content: [
                    {
                        type: "text",
                        text: `❌ **Error generating resume:** ${error.message}`,
                    },
                ],
                isError: true,
            };
        }
    }

    async run() {
        const transport = new StdioServerTransport();
        await this.server.connect(transport);
        console.error("Resume Generator MCP server running on stdio");
    }
}

const server = new ResumeGeneratorServer();
server.run().catch(console.error);
