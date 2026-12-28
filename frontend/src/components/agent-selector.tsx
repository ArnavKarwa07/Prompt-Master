"use client";

import { Code2, PenTool, BarChart3, Wrench, Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";

type AgentType = "auto" | "coding" | "creative" | "analyst" | "general";

interface AgentOption {
  value: AgentType;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  chipBg: string;
  description: string;
}

const agents: AgentOption[] = [
  {
    value: "auto",
    label: "Auto-detect",
    icon: Sparkles,
    chipBg: "bg-[#e9ccff]",
    description: "Best match",
  },
  {
    value: "coding",
    label: "Coding",
    icon: Code2,
    chipBg: "bg-[#dceeff]",
    description: "Code & dev",
  },
  {
    value: "creative",
    label: "Creative",
    icon: PenTool,
    chipBg: "bg-[#ffd731]",
    description: "Writing",
  },
  {
    value: "analyst",
    label: "Analyst",
    icon: BarChart3,
    chipBg: "bg-[#55db9c]",
    description: "Data & logic",
  },
  {
    value: "general",
    label: "General",
    icon: Wrench,
    chipBg: "bg-[#e9e9e9]",
    description: "Everyday",
  },
];

interface AgentSelectorProps {
  value: AgentType;
  onChange: (value: AgentType) => void;
  disabled?: boolean;
}

export function AgentSelector({
  value,
  onChange,
  disabled,
}: AgentSelectorProps) {
  return (
    <fieldset className="space-y-2.5" disabled={disabled}>
      <legend className="text-sm font-semibold text-black">
        Select Expert Agent
      </legend>
      <div
        role="radiogroup"
        aria-label="Select expert agent"
        className="grid grid-cols-2 xs:grid-cols-3 sm:grid-cols-5 gap-2"
      >
        {agents.map((agent) => {
          const Icon = agent.icon;
          const isSelected = value === agent.value;

          return (
            <button
              key={agent.value}
              type="button"
              role="radio"
              aria-checked={isSelected}
              onClick={() => !disabled && onChange(agent.value)}
              disabled={disabled}
              className={cn(
                "min-h-[68px] p-2.5 rounded-2xl border border-black transition-colors",
                "flex flex-col items-center justify-center gap-1.5 text-center cursor-pointer",
                "focus-visible:outline-2 focus-visible:outline-black focus-visible:outline-offset-2",
                "disabled:opacity-50 disabled:cursor-not-allowed",
                isSelected
                  ? "bg-black text-white"
                  : "bg-white text-black hover:bg-[#e9e9e9]"
              )}
            >
              <span
                className={cn(
                  "w-8 h-8 rounded-full border border-black flex items-center justify-center shrink-0",
                  isSelected ? "bg-white text-black" : agent.chipBg
                )}
              >
                <Icon
                  className="w-4 h-4 text-black shrink-0"
                  aria-hidden="true"
                />
              </span>
              <span className="text-xs font-semibold leading-tight whitespace-nowrap">
                {agent.label}
              </span>
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}
