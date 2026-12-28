"""Core text, JSON parsing, token estimation, diff, and delimiter utilities."""
import difflib
import json
import math
import re
from typing import Any, Optional

_TOKEN_WORD_RE = re.compile(r"\S+")


def estimate_tokens(text: str) -> int:
    """Estimate token count without external network downloads (~1.3x words / ~4 chars)."""
    if not text:
        return 0
    char_est = math.ceil(len(text) / 4)
    word_est = math.ceil(len(_TOKEN_WORD_RE.findall(text)) * 1.3)
    return max(1, round((char_est + word_est) / 2))


def sanitize_untrusted_text(text: str, tags: tuple[str, ...] = ()) -> str:
    """Neutralize XML-like delimiter tags inside untrusted prompt/context input."""
    if not text:
        return ""
    default_tags = (
        "user_prompt",
        "user_goal",
        "objective",
        "context",
        "project_context",
        "knowledge_base",
        "test_input",
        "candidate_prompt",
        "rubric",
        "system",
        "developer",
        "instructions",
        "document",
        "code_data",
        "data",
        "sources",
        "source_text",
        "item",
        "question",
        "reference",
        "request",
    )
    sanitized = text
    for tag in default_tags + tuple(tags):
        pattern = re.compile(rf"<\s*/?\s*{re.escape(tag)}(?:\s+[^>]*)?>", flags=re.IGNORECASE)
        sanitized = pattern.sub(f"[{tag}]", sanitized)
    return sanitized


def _find_balanced_json_object(text: str, start_from: int = 0) -> Optional[tuple[str, int]]:
    """Find the first balanced top-level JSON object starting at or after start_from."""
    start = text.find("{", start_from)
    if start == -1:
        return None
    depth = 0
    in_string = False
    escape = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : idx + 1], start
    return None


def _strip_trailing_commas(text: str) -> str:
    """Remove trailing commas before '}' or ']' ONLY outside quoted JSON strings."""
    out: list[str] = []
    in_string = False
    escape = False
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _try_parse_dict(candidate: str) -> Optional[dict[str, Any]]:
    candidate = candidate.strip()
    if not candidate:
        return None
    for strict in (True, False):
        try:
            obj = json.loads(candidate, strict=strict)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    cleaned = _strip_trailing_commas(candidate)
    if cleaned != candidate:
        for strict in (True, False):
            try:
                obj = json.loads(cleaned, strict=strict)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
    return None


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Safely extract and parse a JSON object from an LLM response."""
    if not raw_text or not raw_text.strip():
        raise ValueError("Empty response; expected a JSON object")

    candidates = [raw_text.strip()]
    candidates.extend(re.findall(r"```json\s*([\s\S]*?)```", raw_text, flags=re.IGNORECASE))
    candidates.extend(re.findall(r"```\s*([\s\S]*?)```", raw_text))
    # Greedy fallback for fenced JSON containing literal triple backticks inside strings.
    candidates.extend(re.findall(r"```json\s*([\s\S]*)```", raw_text, flags=re.IGNORECASE))
    candidates.extend(re.findall(r"```\s*([\s\S]*)```", raw_text))

    for candidate in candidates:
        parsed = _try_parse_dict(candidate)
        if parsed is not None:
            return parsed
        search_pos = 0
        while True:
            found = _find_balanced_json_object(candidate, start_from=search_pos)
            if found is None:
                break
            balanced, obj_start = found
            parsed = _try_parse_dict(balanced)
            if parsed is not None:
                return parsed
            search_pos = obj_start + 1

    raise ValueError("Could not parse a valid JSON object from response")


def unified_diff_summary(before: str, after: str, max_lines: int = 80) -> str:
    """Return a compact unified diff between two prompt versions."""
    lines = list(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile="original",
            tofile="revised",
            lineterm="",
        )
    )
    if len(lines) > max_lines:
        lines = lines[:max_lines] + [f"... ({len(lines) - max_lines} more lines)"]
    return "\n".join(lines)


def extract_template_variables(text: str) -> list[str]:
    """Extract unique placeholder variable names in {{var}} and {var} styles."""
    found: list[str] = []
    seen: set[str] = set()

    # Double curly braces: {{variable_name}}
    for m in re.finditer(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}", text):
        name = m.group(1)
        if name not in seen:
            seen.add(name)
            found.append(name)

    # Single curly braces not part of JSON objects (simple identifiers only)
    for m in re.finditer(r"(?<!\{)\{([a-zA-Z_][a-zA-Z0-9_]*)\}(?!\})", text):
        name = m.group(1)
        if name not in seen:
            seen.add(name)
            found.append(name)

    return found
