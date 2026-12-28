import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Projects & Files",
  description:
    "Organize projects, upload context files for grounded prompt optimization, and review your prompt history.",
};

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
