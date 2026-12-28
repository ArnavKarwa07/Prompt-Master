import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Structured Builder",
  description:
    "Assemble predictable, lint-checked prompts from structured requirements without calling an LLM.",
};

export default function BuilderLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
