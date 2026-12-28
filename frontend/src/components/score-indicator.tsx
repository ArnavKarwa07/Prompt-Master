"use client";

import { cn } from "@/lib/utils";
import { TrendingUp, Award, AlertCircle } from "lucide-react";

interface ScoreIndicatorProps {
  score: number;
  className?: string;
  size?: "sm" | "md" | "lg";
}

function getScoreStyle(score: number): {
  bg: string;
  label: string;
} {
  if (score >= 90) return { bg: "bg-[#ffd731]", label: "Excellent" };
  if (score >= 80) return { bg: "bg-[#ffd731]", label: "Great" };
  if (score >= 70) return { bg: "bg-[#e9ccff]", label: "Good" };
  if (score >= 60) return { bg: "bg-[#e9ccff]", label: "Fair" };
  if (score >= 40) return { bg: "bg-[#fb4903]", label: "Needs Work" };
  return { bg: "bg-[#fb4903]", label: "Poor" };
}

function ScoreIcon({
  score,
  className,
}: {
  score: number;
  className?: string;
}) {
  if (score >= 80) return <Award className={className} aria-hidden="true" />;
  if (score >= 60)
    return <TrendingUp className={className} aria-hidden="true" />;
  return <AlertCircle className={className} aria-hidden="true" />;
}

export function ScoreIndicator({
  score,
  className,
  size = "md",
}: ScoreIndicatorProps) {
  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const circumference = 2 * Math.PI * 42;
  const offset = circumference - (clamped / 100) * circumference;
  const style = getScoreStyle(clamped);

  const sizes = {
    sm: {
      container: "w-24 h-24",
      text: "text-2xl",
      sub: "text-xs",
      label: "text-xs",
    },
    md: {
      container: "w-32 h-32",
      text: "text-3xl",
      sub: "text-xs",
      label: "text-sm",
    },
    lg: {
      container: "w-36 h-36",
      text: "text-4xl",
      sub: "text-xs",
      label: "text-sm",
    },
  };

  return (
    <div
      className={cn("flex flex-col items-center gap-3", className)}
      role="status"
      aria-label={`Prompt score ${clamped} out of 100, ${style.label}`}
    >
      <div
        className={cn(
          "relative rounded-full border border-black flex items-center justify-center",
          style.bg,
          sizes[size].container
        )}
      >
        {/* Flat track + progress ring */}
        <svg
          className="absolute inset-0 -rotate-90 p-1.5"
          viewBox="0 0 100 100"
          aria-hidden="true"
        >
          <circle
            cx="50"
            cy="50"
            r="42"
            fill="none"
            stroke="#000000"
            strokeOpacity="0.16"
            strokeWidth="6"
          />
          <circle
            cx="50"
            cy="50"
            r="42"
            fill="none"
            stroke="#000000"
            strokeWidth="6"
            strokeLinecap="round"
            className="transition-[stroke-dashoffset] duration-300 ease-out motion-reduce:transition-none"
            style={{
              strokeDasharray: circumference,
              strokeDashoffset: offset,
            }}
          />
        </svg>

        {/* Numeric readout */}
        <div className="relative flex flex-col items-center justify-center text-black">
          <span
            className={cn(
              "font-bold leading-none tabular-nums tracking-tight",
              sizes[size].text
            )}
          >
            {clamped}
          </span>
          <span
            className={cn(
              "font-semibold tabular-nums text-black/75 mt-0.5",
              sizes[size].sub
            )}
          >
            / 100
          </span>
        </div>
      </div>

      <span
        className={cn(
          "slush-badge inline-flex items-center gap-1.5 rounded-full border border-black bg-white px-3.5 py-1 font-semibold text-black whitespace-nowrap",
          sizes[size].label
        )}
      >
        <ScoreIcon className="w-4 h-4 shrink-0" score={clamped} />
        <span>{style.label}</span>
      </span>
    </div>
  );
}
