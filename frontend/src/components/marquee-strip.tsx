import { cn } from "@/lib/utils";

const DEFAULT_ITEMS = [
  "Prompt Master",
  "Instant Prompt Checks",
  "Structured Builder",
  "Rubric Scoring",
  "Side-by-Side Compare",
  "14 Ready Templates",
  "Works with MCP & CLI",
  "Gemini · OpenRouter · Groq · Cerebras · Ollama",
];

interface MarqueeStripProps {
  items?: string[];
  className?: string;
}

/**
 * Flush #000000 full-bleed scrolling announcement bar.
 * Pauses on hover/focus and disables motion under prefers-reduced-motion.
 */
export function MarqueeStrip({
  items = DEFAULT_ITEMS,
  className,
}: MarqueeStripProps) {
  return (
    <div
      className={cn(
        "slush-marquee w-full overflow-hidden bg-[#000000] text-[#ffffff] border-y border-black py-3 select-none",
        className
      )}
      role="region"
      aria-label="Prompt Master highlights"
    >
      <div className="slush-marquee-track items-center gap-6 px-3">
        {/* Track 1 */}
        <div className="flex items-center gap-6 shrink-0">
          {items.map((item, idx) => (
            <span
              key={`a-${idx}`}
              className="inline-flex items-center gap-6 text-tier-caption font-bold uppercase tracking-[0.06em] whitespace-nowrap"
            >
              <span>{item}</span>
              <span
                className="h-2 w-2 rounded-full bg-[#4da2ff] shrink-0"
                aria-hidden="true"
              />
            </span>
          ))}
        </div>

        {/* Track 2 (seamless duplicate, hidden from screen readers and reduced motion) */}
        <div
          className="flex items-center gap-6 shrink-0 motion-reduce:hidden"
          aria-hidden="true"
        >
          {items.map((item, idx) => (
            <span
              key={`b-${idx}`}
              className="inline-flex items-center gap-6 text-tier-caption font-bold uppercase tracking-[0.06em] whitespace-nowrap"
            >
              <span>{item}</span>
              <span
                className="h-2 w-2 rounded-full bg-[#55db9c] shrink-0"
                aria-hidden="true"
              />
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
