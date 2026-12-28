/**
 * Client-side export helpers for Prompt Master.
 * Supports Markdown/JSON downloads, POSIX-escaped CLI commands, MCP payloads,
 * and Agent Skills SKILL.md stubs. Zero dependencies, SSR-safe.
 */

export interface PromptExportOptions {
  title?: string;
  prompt: string;
  objective?: string;
  taskType?: string;
  score?: number | null;
  estimatedTokens?: number | null;
  notes?: string[];
  optimizedPrompt?: string;
}

export interface CliCommandOptions {
  prompt: string;
  objective?: string;
  rubricId?: string;
  taskType?: string;
  useModel?: boolean;
}

export interface SkillStubOptions {
  name: string;
  description: string;
  prompt: string;
}

function shellEscapePosix(value: string): string {
  return `'${value.replace(/'/g, `'\\''`)}'`;
}

function slugifySkillName(raw: string): string {
  const slug = raw
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 64);
  return slug || "custom-prompt-skill";
}

function yamlQuote(value: string): string {
  return JSON.stringify(value.replace(/\s+/g, " ").trim());
}

function getBacktickFence(content: string): string {
  const matches = content.match(/`+/g);
  let longest = 0;
  if (matches) {
    for (const run of matches) {
      if (run.length > longest) longest = run.length;
    }
  }
  return "`".repeat(Math.max(3, longest + 1));
}

/**
 * Trigger a safe browser file download via Blob + object URL cleanup.
 * Returns `false` when called outside a browser DOM environment.
 */
export function downloadTextFile(
  filename: string,
  content: string,
  mimeType: string = "text/plain;charset=utf-8"
): boolean {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return false;
  }
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.rel = "noopener";
  document.body.appendChild(link);
  try {
    link.click();
  } finally {
    document.body.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }
  return true;
}

export function formatPromptAsMarkdown(opts: PromptExportOptions): string {
  const lines: string[] = [];
  lines.push(`# ${opts.title?.trim() || "Prompt Master Export"}`);
  lines.push("");

  const meta: string[] = [];
  if (opts.objective?.trim()) {
    meta.push(`- **Objective:** ${opts.objective.trim()}`);
  }
  if (opts.taskType?.trim()) {
    meta.push(`- **Task type:** ${opts.taskType.trim()}`);
  }
  if (typeof opts.score === "number" && Number.isFinite(opts.score)) {
    meta.push(`- **Structural score:** ${Math.round(opts.score)}/100`);
  }
  if (
    typeof opts.estimatedTokens === "number" &&
    Number.isFinite(opts.estimatedTokens)
  ) {
    meta.push(`- **Estimated tokens:** ${Math.round(opts.estimatedTokens)}`);
  }

  if (meta.length > 0) {
    lines.push("## Metadata");
    lines.push("");
    lines.push(...meta);
    lines.push("");
  }

  const promptFence = getBacktickFence(opts.prompt);
  lines.push("## Prompt");
  lines.push("");
  lines.push(`${promptFence}text`);
  lines.push(opts.prompt);
  lines.push(promptFence);

  if (opts.optimizedPrompt && opts.optimizedPrompt.trim()) {
    const optFence = getBacktickFence(opts.optimizedPrompt);
    lines.push("");
    lines.push("## Optimized Prompt");
    lines.push("");
    lines.push(`${optFence}text`);
    lines.push(opts.optimizedPrompt);
    lines.push(optFence);
  }

  if (opts.notes && opts.notes.length > 0) {
    lines.push("");
    lines.push("## Notes");
    lines.push("");
    for (const note of opts.notes) {
      lines.push(`- ${note}`);
    }
  }

  lines.push("");
  return lines.join("\n");
}

export function formatPromptAsJson(opts: PromptExportOptions): string {
  const payload = {
    title: opts.title?.trim() || "Prompt Master Export",
    exported_at: new Date().toISOString(),
    objective: opts.objective?.trim() || null,
    task_type: opts.taskType?.trim() || null,
    score:
      typeof opts.score === "number" && Number.isFinite(opts.score)
        ? Math.round(opts.score)
        : null,
    estimated_tokens:
      typeof opts.estimatedTokens === "number" &&
      Number.isFinite(opts.estimatedTokens)
        ? Math.round(opts.estimatedTokens)
        : null,
    prompt: opts.prompt,
    optimized_prompt: opts.optimizedPrompt ?? null,
    notes: opts.notes ?? [],
  };
  return `${JSON.stringify(payload, null, 2)}\n`;
}

export function buildCliCommand(
  action: "lint" | "evaluate" | "improve",
  opts: CliCommandOptions
): string {
  const parts: string[] = ["promptmaster", action, shellEscapePosix(opts.prompt)];

  if (opts.objective && opts.objective.trim()) {
    parts.push("--objective", shellEscapePosix(opts.objective.trim()));
  }
  if (opts.taskType && opts.taskType.trim()) {
    parts.push("--task-type", shellEscapePosix(opts.taskType.trim()));
  }
  if (action === "evaluate") {
    if (opts.rubricId && opts.rubricId.trim()) {
      parts.push("--rubric", shellEscapePosix(opts.rubricId.trim()));
    }
    if (opts.useModel === false) {
      parts.push("--no-model");
    }
  }

  return parts.join(" ");
}

export function buildMcpPayload(
  toolName: string,
  args: Record<string, unknown>
): string {
  return JSON.stringify(
    {
      tool: toolName,
      arguments: args,
    },
    null,
    2
  );
}

export function buildSkillStub(opts: SkillStubOptions): string {
  const skillName = slugifySkillName(opts.name);
  const safeDescription = yamlQuote(
    opts.description.trim() || `Reusable prompt skill for ${skillName}.`
  );
  const body = opts.prompt.trim();

  return [
    "---",
    `name: ${skillName}`,
    `description: ${safeDescription}`,
    "---",
    "",
    `# ${opts.name.trim() || skillName}`,
    "",
    "## Instructions",
    "",
    body,
    "",
  ].join("\n");
}
