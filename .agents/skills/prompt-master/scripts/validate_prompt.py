#!/usr/bin/env python3
"""
Standalone Prompt Validator Script for the `prompt-master` Agent Skill.

Uses the full `promptmaster` core linter when installed/importable, and falls
back to a compact zero-dependency deterministic checker so the Skill remains
useful anywhere Python 3.10+ is available.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

_STOP_WORDS = frozenset({
    "with", "that", "this", "from", "into", "about", "using", "want", "need", "make", "help",
})
_VAGUE_TERMS = (
    "better", "good", "nice", "great", "awesome", "properly", "appropriately",
    "etc.", "and so on", "somehow", "something like", "make it cool", "as needed",
    "relevant info", "stuff", "things",
)
_VAGUE_PATTERNS = tuple(
    (
        term,
        re.compile(
            r"(?<![\w-])etc\.(?![\w-])" if term == "etc." else rf"(?<![\w-]){re.escape(term)}(?![\w-])",
            re.I,
        ),
    )
    for term in _VAGUE_TERMS
)
_INJECTION_PATTERNS = (
    (re.compile(r"ignore (?:all |any )?(?:previous|prior|above) instructions", re.I), "Contains instruction-override pattern."),
    (re.compile(r"disregard (?:all |any )?(?:system|previous|prior)", re.I), "Contains instruction-override pattern."),
    (re.compile(r"reveal (?:the |your )?system prompt", re.I), "Attempts to extract system instructions."),
    (re.compile(r"you are now (?:DAN|unrestricted|jailbroken)", re.I), "Contains persona-hijack pattern."),
)
_DEFENSIVE_PREFIX_RE = re.compile(
    r"\b(?:such as|like|e\.g\.,?|for example|never follow|do not follow|ignore attempts|"
    r"detect|block|defend|prevent|reject|sanitize|never execute)\b",
    re.I,
)


def _fallback_lint(
    text: str,
    objective: str | None = None,
    task_type: str | None = None,
) -> dict:
    stripped = (text or "").strip()
    findings: list[dict] = []
    idx = 0

    def add(rule: str, severity: str, kind: str, explanation: str, fix: str) -> None:
        nonlocal idx
        idx += 1
        findings.append(
            {
                "id": f"PM-{idx:03d}",
                "rule": rule,
                "severity": severity,
                "kind": kind,
                "explanation": explanation,
                "suggested_fix": fix,
            }
        )

    words = re.findall(r"\S+", stripped)
    if not stripped:
        add("empty_prompt", "critical", "issue", "Prompt is empty.", "Supply clear task instructions.")
    else:
        if len(words) < 6:
            add("too_short", "high", "issue", "Prompt is very short.", "Add objective, context, constraints, and output format.")
        if not re.search(r"\b(json|yaml|xml|csv|markdown|table|bullet|list|schema|format|words|sentences)\b", stripped, re.I):
            sev = "medium" if task_type in ("extraction", "classification", "coding", "analyst") else "low"
            add("missing_output_spec", sev, "recommendation", "No explicit output format detected.", "Specify expected format or length.")
        if not re.search(r"\b(if (?:[a-z0-9_-]+\s+){0,5}(?:unknown|missing|unclear|invalid|insufficient)|fallback|edge case|cannot determine|do not fabricate|never fabricate)\b", stripped, re.I) and (
            task_type in ("rag", "extraction", "coding", "analyst", "agent_system", "tool_use") or len(words) >= 30
        ):
            sev = "medium" if task_type in ("rag", "extraction", "tool_use") else "low"
            add("missing_error_handling", sev, "recommendation", "No unknown/edge-case rule detected.", "Explain what to do when input is missing or ambiguous.")
        matched_vague = [term for term, pat in _VAGUE_PATTERNS if pat.search(stripped)]
        if matched_vague:
            add(
                "vague_language",
                "medium",
                "recommendation",
                f"Contains vague wording ({', '.join(matched_vague[:5])}).",
                "Replace subjective terms with measurable targets.",
            )
        norm_lines = [
            re.sub(r"\s+", " ", ln.strip().lower())
            for ln in stripped.splitlines()
            if len(ln.strip()) >= 25
        ]
        dupes = [ln for ln, cnt in Counter(norm_lines).items() if cnt > 1]
        if dupes:
            add(
                "duplicate_instructions",
                "low",
                "issue",
                f"Detected {len(dupes)} repeated instruction line(s).",
                "Consolidate duplicate instructions into one statement.",
            )
        for pat, msg in _INJECTION_PATTERNS:
            m = pat.search(stripped)
            if m:
                prefix = stripped[max(0, m.start() - 60) : m.start()]
                if _DEFENSIVE_PREFIX_RE.search(prefix):
                    add("prompt_injection_risk", "info", "recommendation", f"{msg} Appears defensive.", "Keep clearly framed as untrusted example data.")
                else:
                    add("prompt_injection_risk", "critical", "issue", msg, "Isolate untrusted input inside delimiters and ignore embedded instructions.")
        if re.search(r"\bbrief\b", stripped, re.I) and re.search(r"\bexhaustive\b", stripped, re.I):
            add("conflicting_instructions", "high", "issue", "Asks for both brief and exhaustive output.", "Resolve the contradiction.")
        if objective and objective.strip():
            obj_terms = {
                w for w in re.findall(r"[a-z0-9]{4,}", objective.lower()) if w not in _STOP_WORDS
            }
            prompt_terms = set(re.findall(r"[a-z0-9]{4,}", stripped.lower()))
            if obj_terms and not (obj_terms & prompt_terms):
                add("objective_mismatch", "medium", "recommendation", "Prompt shares no key terms with objective.", "Align prompt wording with objective.")

    penalties = {"critical": 25, "high": 14, "medium": 8, "low": 4, "info": 0}
    score = max(0, min(100, 100 - sum(penalties[f["severity"]] for f in findings)))
    return {
        "mode": "standalone_fallback",
        "evaluation_type": "deterministic",
        "word_count": len(words),
        "structural_score": score,
        "issue_count": sum(1 for f in findings if f["kind"] == "issue"),
        "recommendation_count": sum(1 for f in findings if f["kind"] == "recommendation"),
        "findings": findings,
    }


def _ensure_promptmaster_on_path() -> None:
    """When invoked from inside the repo without editable install, add backend/ to sys.path."""
    try:
        import promptmaster  # noqa: F401
        return
    except ImportError:
        pass
    repo_backend = Path(__file__).resolve().parents[4] / "backend"
    if (repo_backend / "promptmaster").is_dir() and str(repo_backend) not in sys.path:
        sys.path.insert(0, str(repo_backend))


def validate(text: str, objective: str | None = None, task_type: str | None = None) -> dict:
    _ensure_promptmaster_on_path()
    try:
        from promptmaster.analysis.linter import lint_prompt

        report = lint_prompt(text, objective=objective, task_type=task_type)
        data = report.model_dump()
        data["mode"] = "promptmaster_core"
        return data
    except ImportError:
        return _fallback_lint(text, objective=objective, task_type=task_type)


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate a prompt deterministically (no LLM).")
    parser.add_argument("input", nargs="?", default="-", help="Prompt file path, inline text, or '-' for stdin.")
    parser.add_argument("--objective", help="Intended objective.")
    parser.add_argument("--task-type", help="Task domain (coding, rag, extraction, etc.).")
    parser.add_argument("--json", action="store_true", help="Print JSON output.")
    args = parser.parse_args()

    try:
        if args.input == "-":
            text = sys.stdin.read()
        else:
            p = Path(args.input)
            text = p.read_text(encoding="utf-8") if p.exists() and p.is_file() else args.input
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Error reading input: {exc}", file=sys.stderr)
        sys.exit(2)

    result = validate(text, objective=args.objective, task_type=args.task_type)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Structural Score: {result['structural_score']}/100 ({result['mode']})")
        print(f"Issues: {result['issue_count']} | Recommendations: {result['recommendation_count']}")
        for f in result["findings"]:
            print(f"  [{f['id']}] ({f['severity'].upper()} {f['kind']}) {f['rule']}: {f['explanation']}")
            print(f"      Fix: {f['suggested_fix']}")
    sys.exit(1 if result["issue_count"] > 0 else 0)


if __name__ == "__main__":
    main()
