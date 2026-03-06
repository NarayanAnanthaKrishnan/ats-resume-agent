import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import fs from "fs";

import path from "path";
import { fileURLToPath } from "url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

async function run() {
    const transport = new StdioClientTransport({
        command: "node",
        args: [path.join(__dirname, "server.js")]
    });

    const client = new Client(
        { name: "test-client", version: "1.0.0" },
        { capabilities: {} }
    );

    await client.connect(transport);
    console.log("Connected to MCP server.");

    const resumeDataPath = path.join(__dirname, "..", "output", "tailored_resume.json");
    const resumeData = JSON.parse(fs.readFileSync(resumeDataPath, "utf8"));

    console.log("Calling generate_resume tool...");
    try {
        const result = await client.callTool({
            name: "generate_resume",
            arguments: {
                resumeData: resumeData,
                filename: "Tailored-Resume"
            }
        });

        console.log("Result:");
        console.log(result.content[0].text);
    } catch (err) {
        console.error("Tool execution failed:", err);
    } finally {
        process.exit(0);
    }
}

run().catch(console.error);
