"""
Prompt Master CLI.

Thin command-line wrapper over the shared `promptmaster` core engine.
Works independently of the Next.js frontend, Clerk, and Supabase.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
from typing import Any, Optional

from promptmaster.analysis.linter import lint_prompt
from promptmaster.construction.builder import build_prompt_async
from promptmaster.core.config import load_env_file
from promptmaster.evaluation.engine import evaluate_prompt
from promptmaster.evaluation.rubrics import list_rubrics
from promptmaster.experiments.compare import compare_prompts
from promptmaster.experiments.runner import run_prompt_tests
from promptmaster.knowledge.index import list_knowledge_docs, search_knowledge
from promptmaster.models.schemas import PromptCandidate, PromptRequirements, TestCase
from promptmaster.optimization.optimizer import improve_prompt
from promptmaster.providers.base import ProviderError
from promptmaster.templates.catalog import get_template, list_templates
from promptmaster.templates.renderer import render_prompt_template

_MAX_CLI_INPUT_CHARS = 500_000


def _read_text_input(source: Optional[str], file_path: Optional[str] = None) -> str:
    if file_path is not None:
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"Input file not found: {file_path}")
        if path.stat().st_size > _MAX_CLI_INPUT_CHARS * 4:
            raise ValueError(f"Input file exceeds maximum allowed size ({_MAX_CLI_INPUT_CHARS} chars).")
        text = path.read_text(encoding="utf-8")
    elif source is None or source == "-":
        text = sys.stdin.read(_MAX_CLI_INPUT_CHARS + 1)
    else:
        path = Path(source)
        if path.exists() and path.is_file():
            if path.stat().st_size > _MAX_CLI_INPUT_CHARS * 4:
                raise ValueError(f"Input file exceeds maximum allowed size ({_MAX_CLI_INPUT_CHARS} chars).")
            text = path.read_text(encoding="utf-8")
        else:
            text = source
    if len(text) > _MAX_CLI_INPUT_CHARS:
        raise ValueError(f"Input exceeds maximum allowed length of {_MAX_CLI_INPUT_CHARS} characters.")
    return text


def _read_json_file(path_str: str) -> Any:
    path = Path(path_str)
    if not path.exists():
        raise FileNotFoundError(f"JSON file not found: {path_str}")
    return json.loads(path.read_text(encoding="utf-8"))


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _cmd_lint(args: argparse.Namespace) -> int:
    text = _read_text_input(args.input, file_path=args.file)
    declared = [v.strip() for v in args.vars.split(",") if v.strip()] if args.vars else None
    context_text = _read_text_input(args.context) if args.context else None
    report = lint_prompt(
        prompt=text,
        objective=args.objective,
        task_type=args.task_type,
        declared_variables=declared,
        context_text=context_text,
    )
    if args.json:
        _print_json(report.model_dump())
    else:
        print(f"Structural Score: {report.structural_score}/100 (deterministic)")
        print(
            f"Length: {report.word_count} words / ~{report.estimated_tokens} tokens | "
            f"Issues: {report.issue_count} | Recommendations: {report.recommendation_count}"
        )
        if report.findings:
            print("\nFindings:")
            for f in report.findings:
                print(f"  [{f.id}] ({f.severity.upper()} {f.kind}) {f.rule}: {f.explanation}")
                print(f"      Fix: {f.suggested_fix}")
        else:
            print("\nNo structural findings.")
    if args.fail_on_issues and report.issue_count > 0:
        return 1
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    if args.requirements:
        reqs = PromptRequirements(**_read_json_file(args.requirements))
    else:
        if not args.objective:
            print("Error: provide --objective or --requirements <file.json>.", file=sys.stderr)
            return 2
        reqs = PromptRequirements(
            objective=args.objective,
            role=args.role,
            task_description=args.task,
            background=args.background,
            audience=args.audience,
            input_variables=[v.strip() for v in args.vars.split(",") if v.strip()] if args.vars else [],
            constraints=args.constraint or [],
            output_format=args.output_format,
            delimiter_style=args.style,
        )

    result = asyncio.run(build_prompt_async(reqs, refine_with_llm=args.refine))
    if args.json:
        _print_json(result.model_dump())
    else:
        print(result.prompt)
        print(
            f"\n---\nSections: {', '.join(result.sections_included)} | "
            f"~{result.estimated_tokens} tokens | Structural Score: {result.lint_report.structural_score}/100"
        )
    return 0


def _cmd_improve(args: argparse.Namespace) -> int:
    text = _read_text_input(args.input, file_path=args.file)
    declared = [v.strip() for v in args.vars.split(",") if v.strip()] if args.vars else None
    context_text = _read_text_input(args.context) if args.context else None
    result = asyncio.run(
        improve_prompt(
            prompt=text,
            objective=args.objective,
            task_type=args.task_type,
            constraints_to_preserve=args.preserve,
            declared_variables=declared,
            context_text=context_text,
            model_override=args.model,
        )
    )
    if args.json:
        _print_json(result.model_dump())
    else:
        print("=== Optimized Prompt ===")
        print(result.optimized_prompt)
        print(f"\n=== Change Summary ({result.provider}/{result.model}) ===")
        print(result.change_summary)
        print(
            f"Structural Score: {result.original_lint.structural_score} -> {result.optimized_lint.structural_score} | "
            f"Token delta: {result.token_delta:+d}"
        )
        if result.changes_made:
            for item in result.changes_made:
                print(f"  - {item}")
    return 0


def _cmd_evaluate(args: argparse.Namespace) -> int:
    text = _read_text_input(args.input, file_path=args.file)
    declared = [v.strip() for v in args.vars.split(",") if v.strip()] if args.vars else None
    context_text = _read_text_input(args.context) if args.context else None
    result = asyncio.run(
        evaluate_prompt(
            prompt=text,
            objective=args.objective,
            rubric_id=args.rubric,
            use_model=not args.no_model,
            model_override=args.model,
            declared_variables=declared,
            context_text=context_text,
        )
    )
    if args.json:
        _print_json(result.model_dump())
    else:
        print(f"Rubric: {result.rubric_id} v{result.rubric_version}")
        print(f"Structural Score (deterministic): {result.structural_score}/100")
        if result.model_score is not None:
            print(f"Model Score (model_judgment, {result.provider}/{result.model}): {result.model_score}/100")
            if result.model_summary:
                print(f"Summary: {result.model_summary}")
        if result.warning:
            print(f"Note: {result.warning}")
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    if args.candidates_file:
        raw_candidates = _read_json_file(args.candidates_file)
        candidates = [PromptCandidate(**c) for c in raw_candidates]
    else:
        if not args.a or not args.b:
            print("Error: provide --candidates-file or both --a and --b.", file=sys.stderr)
            return 2
        candidates = [
            PromptCandidate(label="A", prompt=_read_text_input(args.a)),
            PromptCandidate(label="B", prompt=_read_text_input(args.b)),
        ]
    test_cases = None
    if args.tests:
        raw_tests = _read_json_file(args.tests)
        test_cases = [TestCase(**tc) for tc in raw_tests]

    report = asyncio.run(
        compare_prompts(
            candidates=candidates,
            objective=args.objective,
            rubric_id=args.rubric,
            use_model_eval=args.use_model_eval,
            test_cases=test_cases,
        )
    )
    if args.json:
        _print_json(report.model_dump())
    else:
        print(f"Comparison Mode: {report.comparison_mode} | Rubric: {report.rubric_id} v{report.rubric_version}")
        for c in report.candidates:
            extra = f" | pass_rate={c.pass_rate*100:.1f}%" if c.pass_rate is not None else ""
            print(
                f"  - {c.label}: structural={c.structural_score}/100 | issues={c.issue_count} | ~{c.estimated_tokens} tok{extra}"
            )
        print(f"\nRecommendation: {report.recommendation_reason}")
        for lim in report.limitations:
            print(f"Limitation: {lim}")
    return 0


def _cmd_test(args: argparse.Namespace) -> int:
    prompt_text = _read_text_input(args.prompt)
    raw_tests = _read_json_file(args.cases)
    test_cases = [TestCase(**tc) for tc in raw_tests]
    report = asyncio.run(
        run_prompt_tests(
            prompt=prompt_text,
            test_cases=test_cases,
            prompt_label=args.label,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
            model_override=args.model,
        )
    )
    if args.json:
        _print_json(report.model_dump())
    else:
        print(f"Model: {report.provider}/{report.model} | Temp: {report.temperature}")
        print(
            f"Pass Rate: {report.pass_rate*100:.1f}% ({report.passed_cases}/{report.total_cases}) | "
            f"Failed: {report.failed_cases} | Errors: {report.error_cases}"
        )
        if report.avg_latency_ms is not None:
            print(f"Avg Latency: {report.avg_latency_ms} ms")
        if report.total_tokens is not None:
            print(f"Reported Tokens: {report.total_tokens}")
        for r in report.results:
            status = "PASS" if r.checks_passed else ("ERROR" if r.error else "FAIL")
            detail = r.error or "; ".join(r.failed_checks)
            print(f"  [{status}] {r.test_case_id} {('- ' + detail) if detail else ''}")
        if report.notes:
            print("\nNotes:")
            for note in report.notes:
                print(f"  - {note}")
    return 0 if report.failed_cases == 0 and report.error_cases == 0 else 1


def _cmd_rubrics(args: argparse.Namespace) -> int:
    rubrics = list_rubrics()
    if args.json:
        _print_json([r.model_dump() for r in rubrics])
    else:
        for r in rubrics:
            print(f"  {r.id:<16} v{r.version} [{r.domain}] — {r.name} ({len(r.criteria)} criteria, total={r.total_weight})")
    return 0


def _cmd_templates(args: argparse.Namespace) -> int:
    if args.render:
        variables = _read_json_file(args.vars_file) if args.vars_file else {}
        if args.var:
            for item in args.var:
                if "=" not in item:
                    print(f"Error: invalid --var '{item}', expected key=value.", file=sys.stderr)
                    return 2
                k, v = item.split("=", 1)
                variables[k.strip()] = v
        rendered = render_prompt_template(args.render, variables)
        if args.json:
            _print_json(rendered.model_dump())
        else:
            print(rendered.rendered_prompt)
        return 0

    if args.show:
        tmpl = get_template(args.show)
        if args.json:
            _print_json(tmpl.model_dump())
        else:
            print(f"{tmpl.name} ({tmpl.id} v{tmpl.version}) [{tmpl.category}]")
            print(tmpl.description)
            print("\nVariables:")
            for v in tmpl.variables:
                req = "required" if v.required else f"optional, default={v.default!r}"
                print(f"  - {v.name} ({v.type}, {req}): {v.description}")
            print("\nTemplate:\n" + tmpl.template)
        return 0

    templates = list_templates(category=args.category)
    if args.json:
        _print_json([t.model_dump() for t in templates])
    else:
        for t in templates:
            print(f"  {t.id:<24} [{t.category}] v{t.version} — {t.description}")
    return 0


def _cmd_knowledge(args: argparse.Namespace) -> int:
    if args.search:
        hits = search_knowledge(args.search, top_k=args.top_k)
        if args.json:
            _print_json(hits)
        else:
            for h in hits:
                print(f"  {h['id']} (score={h['score']}) — {h['title']}")
                print(f"    {h['summary']}")
        return 0
    docs = list_knowledge_docs()
    if args.json:
        _print_json([d.model_dump() for d in docs])
    else:
        for d in docs:
            print(f"  {d.id:<30} [{d.category}] — {d.title}")
    return 0


def _cmd_mcp(args: argparse.Namespace) -> int:
    from promptmaster.mcp_server.server import build_http_app, create_mcp_server
    import uvicorn

    if args.transport == "stdio":
        create_mcp_server().run(transport="stdio")
    else:
        app = build_http_app(host=args.host, streamable_http_path=args.path)
        uvicorn.run(app, host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="promptmaster",
        description="Prompt Master — LLM Engineering Toolkit CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # lint
    p_lint = sub.add_parser("lint", help="Deterministic prompt validation (no LLM required).")
    p_lint.add_argument("input", nargs="?", default="-", help="Prompt file path, inline text, or '-' for stdin.")
    p_lint.add_argument("--file", help="Explicit path to a prompt file.")
    p_lint.add_argument("--objective", help="Intended prompt objective.")
    p_lint.add_argument("--task-type", help="Task domain (coding, rag, extraction, classification, agent_system, etc.).")
    p_lint.add_argument("--vars", help="Comma-separated list of declared input variable names.")
    p_lint.add_argument("--context", help="Optional context file path or inline text.")
    p_lint.add_argument("--fail-on-issues", action="store_true", help="Exit 1 when definite issues are found.")
    p_lint.add_argument("--json", action="store_true", help="Output structured JSON.")
    p_lint.set_defaults(func=_cmd_lint)

    # build
    p_build = sub.add_parser("build", help="Construct a prompt from structured requirements.")
    p_build.add_argument("--requirements", help="JSON file matching PromptRequirements schema.")
    p_build.add_argument("--objective", help="Prompt objective.")
    p_build.add_argument("--role", help="Role or operating context.")
    p_build.add_argument("--task", help="Task description.")
    p_build.add_argument("--background", help="Background context.")
    p_build.add_argument("--audience", help="Target audience.")
    p_build.add_argument("--vars", help="Comma-separated input variables.")
    p_build.add_argument("--constraint", action="append", help="Constraint (repeatable).")
    p_build.add_argument("--output-format", help="Expected output format.")
    p_build.add_argument("--style", choices=["markdown", "xml"], default="markdown")
    p_build.add_argument("--refine", action="store_true", help="Optionally refine with configured LLM provider.")
    p_build.add_argument("--json", action="store_true", help="Output structured JSON.")
    p_build.set_defaults(func=_cmd_build)

    # improve
    p_imp = sub.add_parser("improve", help="Optimize a prompt using a configured LLM provider.")
    p_imp.add_argument("input", nargs="?", default="-", help="Prompt file path, inline text, or '-' for stdin.")
    p_imp.add_argument("--file", help="Explicit path to a prompt file.")
    p_imp.add_argument("--objective", help="Intended objective.")
    p_imp.add_argument("--task-type", help="Task domain.")
    p_imp.add_argument("--vars", help="Comma-separated list of declared input variable names.")
    p_imp.add_argument("--context", help="Optional context file path or inline text.")
    p_imp.add_argument("--preserve", action="append", help="Explicit constraint to preserve (repeatable).")
    p_imp.add_argument("--model", help="Override model ID.")
    p_imp.add_argument("--json", action="store_true", help="Output structured JSON.")
    p_imp.set_defaults(func=_cmd_improve)

    # evaluate
    p_eval = sub.add_parser("evaluate", help="Evaluate a prompt against a rubric.")
    p_eval.add_argument("input", nargs="?", default="-", help="Prompt file path, inline text, or '-' for stdin.")
    p_eval.add_argument("--file", help="Explicit path to a prompt file.")
    p_eval.add_argument("--objective", help="Intended objective.")
    p_eval.add_argument("--rubric", default="general", help="Rubric ID (general, coding, creative, analyst, agent_system, tool_use, rag).")
    p_eval.add_argument("--vars", help="Comma-separated list of declared input variable names.")
    p_eval.add_argument("--context", help="Optional context file path or inline text.")
    p_eval.add_argument("--no-model", action="store_true", help="Deterministic structural evaluation only.")
    p_eval.add_argument("--model", help="Override model ID for evaluation.")
    p_eval.add_argument("--json", action="store_true", help="Output structured JSON.")
    p_eval.set_defaults(func=_cmd_evaluate)

    # rubrics
    p_rub = sub.add_parser("rubrics", help="List available evaluation rubrics.")
    p_rub.add_argument("--json", action="store_true", help="Output structured JSON.")
    p_rub.set_defaults(func=_cmd_rubrics)

    # compare
    p_cmp = sub.add_parser("compare", help="Compare two or more prompt candidates.")
    p_cmp.add_argument("--a", help="Candidate A prompt file or text.")
    p_cmp.add_argument("--b", help="Candidate B prompt file or text.")
    p_cmp.add_argument("--candidates-file", help="JSON array of {label, prompt}.")
    p_cmp.add_argument("--objective", required=True, help="Shared objective.")
    p_cmp.add_argument("--rubric", default="general")
    p_cmp.add_argument("--use-model-eval", action="store_true")
    p_cmp.add_argument("--tests", help="JSON file containing TestCase objects for execution comparison.")
    p_cmp.add_argument("--json", action="store_true")
    p_cmp.set_defaults(func=_cmd_compare)

    # test
    p_test = sub.add_parser("test", help="Run a prompt against test cases on a live provider.")
    p_test.add_argument("prompt", help="Prompt file path or inline text.")
    p_test.add_argument("--cases", required=True, help="JSON file with TestCase array.")
    p_test.add_argument("--label", default="candidate")
    p_test.add_argument("--temperature", type=float, default=0.0)
    p_test.add_argument("--max-tokens", type=int, default=None)
    p_test.add_argument("--model", help="Override model ID.")
    p_test.add_argument("--json", action="store_true")
    p_test.set_defaults(func=_cmd_test)

    # templates
    p_tmpl = sub.add_parser("templates", help="List, inspect, or render versioned prompt templates.")
    p_tmpl.add_argument("--category", help="Filter by category.")
    p_tmpl.add_argument("--show", help="Show full metadata and body for template ID.")
    p_tmpl.add_argument("--render", help="Render template ID.")
    p_tmpl.add_argument("--vars-file", help="JSON file with variable values.")
    p_tmpl.add_argument("--var", action="append", help="Variable key=value (repeatable).")
    p_tmpl.add_argument("--json", action="store_true")
    p_tmpl.set_defaults(func=_cmd_templates)

    # knowledge
    p_kb = sub.add_parser("knowledge", help="Browse or search the reference knowledge base.")
    p_kb.add_argument("--search", help="Search query.")
    p_kb.add_argument("--top-k", type=int, default=3)
    p_kb.add_argument("--json", action="store_true")
    p_kb.set_defaults(func=_cmd_knowledge)

    # mcp
    p_mcp = sub.add_parser("mcp", help="Start the Prompt Master MCP server.")
    p_mcp.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=os.getenv("MCP_TRANSPORT", "stdio"),
    )
    p_mcp.add_argument("--host", default=os.getenv("MCP_HOST", "127.0.0.1"))
    p_mcp.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", os.getenv("PORT", "8001"))))
    p_mcp.add_argument("--path", default=os.getenv("MCP_PATH", "/mcp"))
    p_mcp.set_defaults(func=_cmd_mcp)

    return parser


def main(argv: Optional[list[str]] = None) -> None:
    load_env_file()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        exit_code = args.func(args)
    except ProviderError as exc:
        print(f"Configuration/Provider Error ({exc.code}): {exc.message}", file=sys.stderr)
        sys.exit(2)
    except (ValueError, KeyError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(2)
    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        sys.exit(1)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
