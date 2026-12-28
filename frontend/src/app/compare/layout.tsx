import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Compare & Test",
  description:
    "Compare prompt candidates side by side with instant structural scoring or live test runs.",
};

export default function CompareLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
