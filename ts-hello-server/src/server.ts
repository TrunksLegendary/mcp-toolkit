import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const server = new McpServer({ name: "hello-mcp-server", version: "0.1.0" });

server.registerTool(
  "hello",
  {
    description: "Say hello to someone",
    inputSchema: { name: z.string().describe("Who to greet") },
  },
  async ({ name }) => ({
    content: [{ type: "text", text: `Hello, ${name}! This is your MCP server responding.` }],
  })
);

server.connect(new StdioServerTransport()).catch((err) => {
  console.error(err);
  process.exit(1);
});
