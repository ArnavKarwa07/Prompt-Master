import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Template Library",
  description:
    "14 versioned, provider-agnostic prompt templates with strict variable validation and structural linting.",
};

export default function TemplatesLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
