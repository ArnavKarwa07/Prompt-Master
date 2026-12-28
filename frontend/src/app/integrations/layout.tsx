import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "MCP, Skill & Free APIs",
  description:
    "Connect Prompt Master to Codex, Claude Code, Cursor, or VS Code, install the Agent Skill, and configure free LLM API providers like Google Gemini.",
};

export default function IntegrationsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
