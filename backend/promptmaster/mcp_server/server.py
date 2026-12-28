"""
Prompt Master MCP Server (official MCP Python SDK v2 — MCPServer).

Supports both local stdio transport and remote Streamable HTTP transport.
Works standalone without Next.js, Clerk, Supabase, or a vector database.
Static tools/resources/prompts work with ZERO LLM API credentials.
"""
import hmac
import json
import logging
from typing import Any, Literal, Optional

logger = logging.getLogger(__name__)

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from promptmaster import __version__
from promptmaster.analysis.linter import lint_prompt as core_lint_prompt
from promptmaster.construction.builder import build_prompt_async as core_build_prompt_async
from promptmaster.core.config import load_toolkit_settings
from promptmaster.evaluation.engine import evaluate_prompt as core_evaluate_prompt
from promptmaster.evaluation.rubrics import get_rubric, list_rubrics
from promptmaster.experiments.compare import compare_prompts as core_compare_prompts
from promptmaster.experiments.runner import run_prompt_tests as core_run_prompt_tests
from promptmaster.knowledge.index import (
    get_knowledge_doc,
    load_sources,
    search_knowledge as core_search_knowledge,
)
from promptmaster.models.schemas import (
    ExamplePair,
    PromptCandidate,
    PromptRequirements,
    RubricDefinition,
    TestCase,
    ToolDefinition,
)
from promptmaster.optimization.optimizer import improve_prompt as core_improve_prompt
from promptmaster.providers.base import ProviderError
from promptmaster.templates.catalog import list_templates as core_list_templates
from promptmaster.templates.renderer import render_prompt_template as core_render_template

SERVER_INSTRUCTIONS = """Prompt Master is an LLM Engineering Toolkit exposing deterministic validation, structured prompt construction, template rendering, rubric evaluation, prompt comparison, and live test execution.

Guidelines for using this server:
- Deterministic tools (require NO LLM key and incur NO token cost): lint_prompt, build_prompt (refine_with_llm=false), list_prompt_templates, render_prompt_template, search_knowledge, compare_prompts (without test_cases), evaluate_prompt (use_model=false).
- Model-dependent tools (require GEMINI_API_KEY [default gemini-3.5-flash-lite], OPENROUTER_API_KEY, GROQ_API_KEY, CEREBRAS_API_KEY, MISTRAL_API_KEY, NVIDIA_API_KEY, local Ollama, or explicit LLM_PROVIDER / LLM_API_KEY / LLM_MODEL; may incur API cost): improve_prompt, evaluate_prompt (use_model=true), run_prompt_tests, compare_prompts (with test_cases), build_prompt (refine_with_llm=true).
- Recommended workflows:
  1. Prompt review: lint_prompt -> evaluate_prompt -> improve_prompt -> lint_prompt
  2. Prompt creation: build_prompt -> lint_prompt
  3. Prompt experimentation: compare_prompts (with test_cases) or run_prompt_tests
- Never confuse structural lint scores with live output quality. Only run_prompt_tests / execution compare_prompts measure actual model outputs.
- Do not pass API keys or secrets as tool arguments."""

_READ_ONLY_LOCAL = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)
_MODEL_CALL_ANNOTATION = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=False,
    open_world_hint=True,
)
_BUILD_PROMPT_ANNOTATION = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=False,
    open_world_hint=True,
)


def _check_input_length(text: str, field_name: str = "prompt") -> None:
    max_chars = load_toolkit_settings().max_input_chars
    if len(text) > max_chars:
        raise ValueError(f"'{field_name}' exceeds maximum allowed length of {max_chars} characters.")


def create_mcp_server() -> MCPServer:
    """Create and configure the Prompt Master MCPServer instance."""
    mcp = MCPServer(
        name="prompt-master",
        title="Prompt Master",
        description="LLM Engineering Toolkit for linting, building, evaluating, comparing, and testing prompts.",
        instructions=SERVER_INSTRUCTIONS,
        version=__version__,
    )

    # ============================================================
    # TOOLS
    # ============================================================

    @mcp.tool(
        name="lint_prompt",
        title="Lint Prompt (Deterministic)",
        description=(
            "Deterministically audit a prompt for structural weaknesses (ambiguity, missing context/output spec, "
            "undefined variables, contradictions, duplicates, injection risks). Requires NO LLM API key."
        ),
        annotations=_READ_ONLY_LOCAL,
        structured_output=True,
    )
    def tool_lint_prompt(
        prompt: str,
        objective: Optional[str] = None,
        task_type: Optional[str] = None,
        declared_variables: Optional[list[str]] = None,
        context_text: Optional[str] = None,
    ) -> dict[str, Any]:
        try:
            _check_input_length(prompt, "prompt")
            if objective:
                _check_input_length(objective, "objective")
            if context_text:
                _check_input_length(context_text, "context_text")
            report = core_lint_prompt(
                prompt=prompt,
                objective=objective,
                task_type=task_type,
                declared_variables=declared_variables,
                context_text=context_text,
            )
            return report.model_dump()
        except ValueError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="build_prompt",
        title="Build Prompt from Structured Requirements",
        description=(
            "Construct a structured, clean prompt from typed requirements (objective, role, context, variables, "
            "tools, constraints, output format, examples, success/failure criteria). Deterministic when "
            "refine_with_llm=false (default); optional LLM refinement requires configured provider credentials."
        ),
        annotations=_BUILD_PROMPT_ANNOTATION,
        structured_output=True,
    )
    async def tool_build_prompt(
        objective: str,
        task_description: Optional[str] = None,
        role: Optional[str] = None,
        background: Optional[str] = None,
        audience: Optional[str] = None,
        input_variables: Optional[list[str]] = None,
        tools: Optional[list[dict[str, Any]]] = None,
        constraints: Optional[list[str]] = None,
        output_format: Optional[str] = None,
        examples: Optional[list[dict[str, Any]]] = None,
        success_criteria: Optional[list[str]] = None,
        failure_handling: Optional[str] = None,
        target_environment: Optional[str] = None,
        delimiter_style: Literal["markdown", "xml"] = "markdown",
        refine_with_llm: bool = False,
    ) -> dict[str, Any]:
        try:
            for field_name, val in (
                ("objective", objective),
                ("task_description", task_description),
                ("role", role),
                ("background", background),
                ("audience", audience),
                ("output_format", output_format),
                ("failure_handling", failure_handling),
                ("target_environment", target_environment),
            ):
                if val:
                    _check_input_length(val, field_name)
            for item in constraints or []:
                _check_input_length(item, "constraints")
            for item in success_criteria or []:
                _check_input_length(item, "success_criteria")
            for ex in examples or []:
                if isinstance(ex, dict):
                    for k in ("input", "output", "explanation"):
                        if isinstance(ex.get(k), str):
                            _check_input_length(ex[k], f"examples.{k}")
            for t in tools or []:
                if isinstance(t, dict):
                    for k in ("name", "description", "parameters", "when_to_use", "failure_behavior"):
                        if isinstance(t.get(k), str):
                            _check_input_length(t[k], f"tools.{k}")
            reqs = PromptRequirements(
                objective=objective,
                task_description=task_description,
                role=role,
                background=background,
                audience=audience,
                input_variables=input_variables or [],
                tools=[ToolDefinition(**t) for t in (tools or [])],
                constraints=constraints or [],
                output_format=output_format,
                examples=[ExamplePair(**e) for e in (examples or [])],
                success_criteria=success_criteria or [],
                failure_handling=failure_handling,
                target_environment=target_environment,
                delimiter_style=delimiter_style,
            )
            result = await core_build_prompt_async(reqs, refine_with_llm=refine_with_llm)
            return result.model_dump()
        except ProviderError as exc:
            return {"error": exc.message, "code": exc.code}
        except (ValueError, KeyError, TypeError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="improve_prompt",
        title="Improve Prompt (LLM-Assisted)",
        description=(
            "Optimize an existing prompt using the configured LLM provider while preserving intent, explicit "
            "constraints, and placeholder variables. Returns original, revised, unified diff, change summary, "
            "and before/after deterministic lint reports. Requires a configured LLM provider."
        ),
        annotations=_MODEL_CALL_ANNOTATION,
        structured_output=True,
    )
    async def tool_improve_prompt(
        prompt: str,
        objective: Optional[str] = None,
        task_type: Optional[str] = None,
        constraints_to_preserve: Optional[list[str]] = None,
        declared_variables: Optional[list[str]] = None,
        context_text: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> dict[str, Any]:
        try:
            _check_input_length(prompt, "prompt")
            if objective:
                _check_input_length(objective, "objective")
            if context_text:
                _check_input_length(context_text, "context_text")
            for c in constraints_to_preserve or []:
                _check_input_length(c, "constraints_to_preserve")
            result = await core_improve_prompt(
                prompt=prompt,
                objective=objective,
                task_type=task_type,
                constraints_to_preserve=constraints_to_preserve,
                declared_variables=declared_variables,
                context_text=context_text,
                model_override=model_override,
            )
            return result.model_dump()
        except ProviderError as exc:
            return {"error": exc.message, "code": exc.code}
        except (ValueError, KeyError, TypeError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="evaluate_prompt",
        title="Evaluate Prompt Against Rubric",
        description=(
            "Evaluate a prompt against a named rubric (general, coding, creative, analyst, agent_system, "
            "tool_use, rag) or a custom rubric definition. Clearly separates deterministic structural checks "
            "from optional probabilistic model judgments (use_model=true requires an LLM provider)."
        ),
        annotations=_MODEL_CALL_ANNOTATION,
        structured_output=True,
    )
    async def tool_evaluate_prompt(
        prompt: str,
        objective: Optional[str] = None,
        rubric_id: str = "general",
        custom_rubric: Optional[dict[str, Any]] = None,
        use_model: bool = True,
        model_override: Optional[str] = None,
        declared_variables: Optional[list[str]] = None,
        context_text: Optional[str] = None,
    ) -> dict[str, Any]:
        try:
            _check_input_length(prompt, "prompt")
            if objective:
                _check_input_length(objective, "objective")
            if context_text:
                _check_input_length(context_text, "context_text")
            parsed_rubric = RubricDefinition(**custom_rubric) if custom_rubric else None
            result = await core_evaluate_prompt(
                prompt=prompt,
                objective=objective,
                rubric_id=rubric_id,
                custom_rubric=parsed_rubric,
                use_model=use_model,
                model_override=model_override,
                declared_variables=declared_variables,
                context_text=context_text,
            )
            return result.model_dump()
        except (ValueError, KeyError, TypeError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="compare_prompts",
        title="Compare Multiple Prompts",
        description=(
            "Compare two or more prompt candidates using the same objective and rubric. Works deterministically "
            "without an LLM when test_cases are omitted (structural comparison only). When test_cases are "
            "supplied, executes each candidate against the configured provider for runtime comparison."
        ),
        annotations=_MODEL_CALL_ANNOTATION,
        structured_output=True,
    )
    async def tool_compare_prompts(
        candidates: list[dict[str, str]],
        objective: str,
        rubric_id: str = "general",
        use_model_eval: bool = False,
        test_cases: Optional[list[dict[str, Any]]] = None,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
    ) -> dict[str, Any]:
        try:
            _check_input_length(objective, "objective")
            if len(candidates) > 10:
                raise ValueError("Maximum 10 candidates allowed per compare_prompts call.")
            parsed_candidates = [PromptCandidate(**c) for c in candidates]
            for c in parsed_candidates:
                _check_input_length(c.prompt, f"candidate[{c.label}].prompt")
            parsed_cases = [TestCase(**tc) for tc in test_cases] if test_cases else None
            if parsed_cases:
                if len(parsed_cases) > 20:
                    raise ValueError("Maximum 20 test cases allowed per compare_prompts call.")
                if len(parsed_candidates) * len(parsed_cases) > 30:
                    raise ValueError(
                        "Maximum 30 candidate x test_case executions allowed per compare_prompts call."
                    )
                for tc in parsed_cases:
                    if tc.user_input:
                        _check_input_length(tc.user_input, f"test_case[{tc.id}].user_input")
            report = await core_compare_prompts(
                candidates=parsed_candidates,
                objective=objective,
                rubric_id=rubric_id,
                use_model_eval=use_model_eval,
                test_cases=parsed_cases,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return report.model_dump()
        except ProviderError as exc:
            return {"error": exc.message, "code": exc.code}
        except (ValueError, KeyError, TypeError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="run_prompt_tests",
        title="Run Prompt Test Cases",
        description=(
            "Execute a prompt against supplied test cases on the configured inference provider. Records real "
            "outputs, measured latency, provider-reported token usage (never fabricated), assertion outcomes, "
            "and errors. Requires a configured LLM provider and incurs API usage."
        ),
        annotations=_MODEL_CALL_ANNOTATION,
        structured_output=True,
    )
    async def tool_run_prompt_tests(
        prompt: str,
        test_cases: list[dict[str, Any]],
        prompt_label: str = "candidate",
        system_prompt: Optional[str] = None,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        model_override: Optional[str] = None,
    ) -> dict[str, Any]:
        try:
            _check_input_length(prompt, "prompt")
            if system_prompt:
                _check_input_length(system_prompt, "system_prompt")
            parsed_cases = [TestCase(**tc) for tc in test_cases]
            if len(parsed_cases) > 20:
                raise ValueError("Maximum 20 test cases allowed per run_prompt_tests call.")
            for tc in parsed_cases:
                if tc.user_input:
                    _check_input_length(tc.user_input, f"test_case[{tc.id}].user_input")
            report = await core_run_prompt_tests(
                prompt=prompt,
                test_cases=parsed_cases,
                prompt_label=prompt_label,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                model_override=model_override,
            )
            return report.model_dump()
        except ProviderError as exc:
            return {"error": exc.message, "code": exc.code}
        except (ValueError, KeyError, TypeError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="list_prompt_templates",
        title="List Prompt Templates",
        description=(
            "List Prompt Master's versioned, provider-agnostic prompt templates with metadata and variable schemas. "
            "Requires NO LLM API key."
        ),
        annotations=_READ_ONLY_LOCAL,
        structured_output=True,
    )
    def tool_list_prompt_templates(category: Optional[str] = None) -> dict[str, Any]:
        templates = core_list_templates(category=category)
        return {
            "count": len(templates),
            "templates": [
                {
                    "id": t.id,
                    "name": t.name,
                    "category": t.category,
                    "version": t.version,
                    "description": t.description,
                    "intended_use": t.intended_use,
                    "variables": [v.model_dump() for v in t.variables],
                    "expected_output_format": t.expected_output_format,
                }
                for t in templates
            ],
        }

    @mcp.tool(
        name="render_prompt_template",
        title="Render Prompt Template",
        description=(
            "Validate supplied variables (required/optional/types) against a template schema and render the "
            "complete prompt along with its deterministic lint report. Requires NO LLM API key."
        ),
        annotations=_READ_ONLY_LOCAL,
        structured_output=True,
    )
    def tool_render_prompt_template(
        template_id: str,
        variables: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        try:
            result = core_render_template(template_id=template_id, variables=variables or {})
            _check_input_length(result.rendered_prompt, "rendered_prompt")
            return result.model_dump()
        except (ValueError, KeyError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="search_knowledge",
        title="Search Prompt Engineering Knowledge Base",
        description=(
            "Lexical full-text search across Prompt Master's source-backed prompt engineering, context engineering, "
            "tool-calling, evaluation, and security references (no vector database required)."
        ),
        annotations=_READ_ONLY_LOCAL,
        structured_output=True,
    )
    def tool_search_knowledge(query: str, top_k: int = 3) -> dict[str, Any]:
        bounded_k = max(1, min(10, int(top_k)))
        hits = core_search_knowledge(query=query, top_k=bounded_k)
        return {"query": query, "results": hits}

    # ============================================================
    # RESOURCES
    # ============================================================

    @mcp.resource(
        "promptmaster://knowledge/foundational-principles",
        name="Core Prompt Engineering Guidance",
        description="Model-agnostic foundational prompt engineering principles.",
        mime_type="text/markdown",
    )
    def res_foundational() -> str:
        return get_knowledge_doc("foundational-principles").content

    @mcp.resource(
        "promptmaster://knowledge/engineering-techniques",
        name="Prompt Patterns & Techniques",
        description="Context-dependent trade-offs for zero-shot, few-shot, delimiters, structured outputs, and reasoning.",
        mime_type="text/markdown",
    )
    def res_techniques() -> str:
        return get_knowledge_doc("engineering-techniques").content

    @mcp.resource(
        "promptmaster://knowledge/context-engineering",
        name="Context Engineering Guidance",
        description="Managing finite attention budgets, progressive disclosure, and context packs.",
        mime_type="text/markdown",
    )
    def res_context() -> str:
        return get_knowledge_doc("context-engineering").content

    @mcp.resource(
        "promptmaster://knowledge/tool-calling-and-agents",
        name="Tool-Calling & Agent Guidelines",
        description="Designing MCP tool specs, agent system prompts, confirmation gates, and error policies.",
        mime_type="text/markdown",
    )
    def res_tools() -> str:
        return get_knowledge_doc("tool-calling-and-agents").content

    @mcp.resource(
        "promptmaster://knowledge/evaluation-methodology",
        name="Evaluation Methodology",
        description="Separating deterministic checks, model judgments, and live golden-dataset execution.",
        mime_type="text/markdown",
    )
    def res_evaluation() -> str:
        return get_knowledge_doc("evaluation-methodology").content

    @mcp.resource(
        "promptmaster://knowledge/security-and-reliability",
        name="Security Recommendations",
        description="Prompt injection defenses, secret handling, and remote MCP authorization guidance.",
        mime_type="text/markdown",
    )
    def res_security() -> str:
        return get_knowledge_doc("security-and-reliability").content

    @mcp.resource(
        "promptmaster://knowledge/rag-and-long-context",
        name="RAG & Long-Context Guidance",
        description="Lexical vs embedding retrieval trade-offs, citations, and abstention rules.",
        mime_type="text/markdown",
    )
    def res_rag() -> str:
        return get_knowledge_doc("rag-and-long-context").content

    @mcp.resource(
        "promptmaster://knowledge/provider-and-model-guidance",
        name="Provider-Specific References",
        description="Dated provider-specific notes for OpenAI, Anthropic, Google, MCP, and Agent Skills.",
        mime_type="text/markdown",
    )
    def res_providers() -> str:
        return get_knowledge_doc("provider-and-model-guidance").content

    @mcp.resource(
        "promptmaster://knowledge/multimodal-prompting",
        name="Multimodal Prompting Guidance",
        description="Best practices for combining text with images, PDFs, diagrams, audio, and video.",
        mime_type="text/markdown",
    )
    def res_multimodal() -> str:
        return get_knowledge_doc("multimodal-prompting").content

    @mcp.resource(
        "promptmaster://rubrics",
        name="Evaluation Rubrics",
        description="All versioned prompt evaluation rubrics in JSON format.",
        mime_type="application/json",
    )
    def res_rubrics() -> str:
        return json.dumps([r.model_dump() for r in list_rubrics()], indent=2)

    @mcp.resource(
        "promptmaster://templates",
        name="Prompt Templates Catalog",
        description="All reusable versioned prompt templates and variable schemas.",
        mime_type="application/json",
    )
    def res_templates() -> str:
        return json.dumps([t.model_dump() for t in core_list_templates()], indent=2)

    @mcp.resource(
        "promptmaster://sources",
        name="Authoritative Knowledge Source Index",
        description="Verified source URLs and last-checked dates for Prompt Master references.",
        mime_type="application/json",
    )
    def res_sources() -> str:
        return json.dumps([s.model_dump() for s in load_sources()], indent=2)

    # ============================================================
    # PROMPTS (Parameterized Reusable Workflows)
    # ============================================================

    @mcp.prompt(
        name="review_prompt",
        title="Review an Existing Prompt",
        description="Run a deterministic lint -> rubric evaluation -> targeted revision workflow on a prompt.",
    )
    def prompt_review(prompt: str, objective: str = "", rubric_id: str = "general") -> str:
        return (
            f"Audit and improve the prompt below for objective: {objective or '(infer from prompt)'}.\n"
            f"Follow this workflow:\n"
            f"1. Call `lint_prompt` on the prompt to inspect definite structural issues and recommendations.\n"
            f"2. Call `evaluate_prompt` with rubric_id='{rubric_id}' (set use_model=false if no LLM key is configured).\n"
            f"3. Call `improve_prompt` if a provider is configured; otherwise propose a targeted manual revision.\n"
            f"4. Re-run `lint_prompt` on the revised prompt and report before/after differences without claiming unproven runtime gains.\n\n"
            f"Prompt:\n```\n{prompt}\n```"
        )

    @mcp.prompt(
        name="build_prompt_from_requirements",
        title="Build a Prompt from Requirements",
        description="Construct and validate a structured prompt from a goal and constraints.",
    )
    def prompt_build(objective: str, constraints: str = "", output_format: str = "") -> str:
        return (
            f"Design a clean, minimal, well-structured prompt for the objective: {objective}\n"
            f"Constraints: {constraints or 'None specified — infer only essentials and mark assumptions.'}\n"
            f"Output format: {output_format or 'Choose an unambiguous format matching the task.'}\n\n"
            f"Workflow: Call `build_prompt` (refine_with_llm=false), then call `lint_prompt` to verify there are no "
            f"undefined variables, contradictions, or missing output specifications."
        )

    @mcp.prompt(
        name="compare_prompt_candidates",
        title="Compare Prompt Candidates",
        description="Compare two prompt versions structurally and, if test cases are available, via live execution.",
    )
    def prompt_compare(candidate_a: str, candidate_b: str, objective: str, rubric_id: str = "general") -> str:
        return (
            f"Compare Candidate A and Candidate B for objective: {objective}\n"
            f"Use `compare_prompts` with rubric_id='{rubric_id}'. If representative test cases are available and "
            f"an LLM provider is configured, include `test_cases` to measure actual outputs; otherwise state clearly "
            f"that the comparison is structural only.\n\n"
            f"Candidate A:\n```\n{candidate_a}\n```\n\nCandidate B:\n```\n{candidate_b}\n```"
        )

    @mcp.prompt(
        name="evaluate_agent_system_prompt",
        title="Evaluate an Agent System Prompt",
        description="Audit an agent system prompt for instruction hierarchy, tool policy, safety, and injection boundaries.",
    )
    def prompt_eval_agent(system_prompt: str) -> str:
        return (
            "Evaluate this agent system prompt using `lint_prompt` (task_type='agent_system') and "
            "`evaluate_prompt` (rubric_id='agent_system'). Read resource `promptmaster://knowledge/tool-calling-and-agents` "
            "and `promptmaster://knowledge/security-and-reliability` if needed.\n"
            "Check: role clarity, instruction hierarchy, tool trigger/failure guidance, confirmation gates for destructive "
            "actions, prompt-injection boundaries, and abstention rules.\n\n"
            f"System Prompt:\n```\n{system_prompt}\n```"
        )

    @mcp.prompt(
        name="design_tool_spec",
        title="Design Tool Description & Schema",
        description="Create or audit an MCP/function-calling tool description, schema, and error contract.",
    )
    def prompt_design_tool(tool_name: str, purpose: str) -> str:
        return (
            f"Design a crisp, unambiguous tool specification for `{tool_name}` ({purpose}).\n"
            "Call `render_prompt_template` with template_id='tool_calling' or read `promptmaster://knowledge/tool-calling-and-agents` "
            "and validate the resulting description with `evaluate_prompt` (rubric_id='tool_use')."
        )

    @mcp.prompt(
        name="review_context_architecture",
        title="Review Context Engineering Architecture",
        description="Evaluate how instructions, state, retrieved docs, and user queries are assembled in context.",
    )
    def prompt_review_context(architecture_summary: str) -> str:
        return (
            "Review the context engineering architecture below. Consult `promptmaster://knowledge/context-engineering` "
            "and `promptmaster://knowledge/rag-and-long-context`.\n"
            "Assess: signal-to-noise ratio, attention/token budget, progressive disclosure, instruction/data separation, "
            "whether lexical search suffices before adding a vector DB, and abstention/citation behavior.\n\n"
            f"Architecture:\n{architecture_summary}"
        )

    return mcp


class BearerAuthASGIMiddleware:
    """Optional Bearer token verification for remote Streamable HTTP MCP deployments."""

    def __init__(self, app: ASGIApp, token: str):
        self.app = app
        self.expected_token = token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Allow unauthenticated GET /health probes for hosting platforms
        if scope.get("path") == "/health" and scope.get("method") in ("GET", "HEAD"):
            resp = JSONResponse({"status": "healthy", "service": "prompt-master-mcp", "version": __version__})
            await resp(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth_value = headers.get(b"authorization", b"").decode("latin-1")
        scheme, sep, provided = auth_value.partition(" ")
        if not sep or scheme.lower() != "bearer" or not provided.strip():
            resp = JSONResponse(
                {"error": "Unauthorized", "detail": "Missing Bearer token"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return

        provided = provided.strip()
        if not hmac.compare_digest(provided, self.expected_token):
            resp = JSONResponse(
                {"error": "Forbidden", "detail": "Invalid Bearer token"},
                status_code=403,
            )
            await resp(scope, receive, send)
            return

        await self.app(scope, receive, send)


class HealthCheckASGIMiddleware:
    """Expose unauthenticated GET/HEAD /health unconditionally for hosting probes."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope.get("path") == "/health"
            and scope.get("method") in ("GET", "HEAD")
        ):
            resp = JSONResponse(
                {"status": "healthy", "service": "prompt-master-mcp", "version": __version__}
            )
            await resp(scope, receive, send)
            return
        await self.app(scope, receive, send)


def build_http_app(host: str = "0.0.0.0", streamable_http_path: str = "/mcp") -> ASGIApp:
    """Build a Streamable HTTP ASGI app for hosted deployment (with optional MCP_AUTH_TOKEN)."""
    mcp = create_mcp_server()
    app: ASGIApp = mcp.streamable_http_app(
        streamable_http_path=streamable_http_path,
        stateless_http=True,
        host=host,
    )
    auth_token = load_toolkit_settings().mcp_auth_token
    if auth_token:
        app = BearerAuthASGIMiddleware(app, auth_token)
    elif host in ("0.0.0.0", "::"):
        logger.warning(
            "SECURITY WARNING: Binding MCP Streamable HTTP server on %s without MCP_AUTH_TOKEN. "
            "Set MCP_AUTH_TOKEN for remote/public deployments or bind to 127.0.0.1.",
            host,
        )
    return HealthCheckASGIMiddleware(app)
