"""
Toolkit Routes
Thin FastAPI wrapper exposing the shared `promptmaster` core engine to the web app.
No duplicated business logic — delegates directly to `promptmaster.*`.
"""
import math
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.config import get_settings
from app.core.rate_limit import limiter
from promptmaster import __version__
from promptmaster.analysis.linter import lint_prompt
from promptmaster.construction.builder import build_prompt_async
from promptmaster.evaluation.engine import evaluate_prompt
from promptmaster.evaluation.rubrics import list_rubrics
from promptmaster.experiments.compare import compare_prompts
from promptmaster.experiments.runner import run_prompt_tests
from promptmaster.knowledge.index import (
    get_knowledge_doc,
    list_knowledge_docs,
    load_sources,
    search_knowledge,
)
from promptmaster.models.schemas import (
    PromptCandidate,
    PromptRequirements,
    RubricDefinition,
    TestCase,
)
from promptmaster.optimization.optimizer import improve_prompt
from promptmaster.providers.base import ProviderError
from promptmaster.providers.registry import ProviderPurpose, get_provider, list_supported_providers
from promptmaster.templates.catalog import list_templates
from promptmaster.templates.renderer import render_prompt_template

router = APIRouter(prefix="/toolkit", tags=["toolkit"])


class LintRequest(BaseModel):
    prompt: str = Field(..., max_length=50000)
    objective: Optional[str] = Field(default=None, max_length=2000)
    task_type: Optional[str] = None
    declared_variables: Optional[list[str]] = None
    context_text: Optional[str] = Field(default=None, max_length=50000)


class BuildRequest(BaseModel):
    requirements: PromptRequirements
    refine_with_llm: bool = False
    model_override: Optional[str] = Field(default=None, max_length=120)


class ImproveRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=50000)
    objective: Optional[str] = Field(default=None, max_length=2000)
    task_type: Optional[str] = None
    constraints_to_preserve: Optional[list[str]] = None
    declared_variables: Optional[list[str]] = None
    context_text: Optional[str] = Field(default=None, max_length=50000)
    model_override: Optional[str] = Field(default=None, max_length=120)

    @field_validator("prompt")
    @classmethod
    def prompt_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Prompt must not be empty or whitespace only")
        return v


class EvaluateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=50000)
    objective: Optional[str] = Field(default=None, max_length=2000)
    rubric_id: str = "general"
    custom_rubric: Optional[RubricDefinition] = None
    use_model: bool = True
    model_override: Optional[str] = Field(default=None, max_length=120)
    declared_variables: Optional[list[str]] = None
    context_text: Optional[str] = Field(default=None, max_length=50000)

    @field_validator("prompt")
    @classmethod
    def prompt_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Prompt must not be empty or whitespace only")
        return v


_MAX_COMPARE_EXECUTIONS = 30


class CompareRequest(BaseModel):
    candidates: list[PromptCandidate] = Field(..., min_length=2, max_length=6)
    objective: str = Field(..., min_length=1, max_length=2000)
    rubric_id: str = "general"
    use_model_eval: bool = False
    test_cases: Optional[list[TestCase]] = Field(default=None, max_length=20)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, gt=0)

    @field_validator("objective")
    @classmethod
    def objective_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Objective must not be empty or whitespace only")
        return v

    @model_validator(mode="after")
    def cap_execution_matrix(self) -> "CompareRequest":
        if self.test_cases and len(self.candidates) * len(self.test_cases) > _MAX_COMPARE_EXECUTIONS:
            raise ValueError(
                f"Too many executions: len(candidates) * len(test_cases) must be <= {_MAX_COMPARE_EXECUTIONS}"
            )
        return self


class TestRunRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=50000)
    test_cases: list[TestCase] = Field(..., min_length=1, max_length=20)
    prompt_label: str = Field(default="candidate", max_length=120)
    system_prompt: Optional[str] = Field(default=None, max_length=20000)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, gt=0)
    model_override: Optional[str] = Field(default=None, max_length=120)


class RenderTemplateRequest(BaseModel):
    template_id: str
    variables: dict[str, Any] = Field(default_factory=dict)


def _toolkit_settings():
    """Return ToolkitSettings honoring both backend/.env (Settings) and os.environ."""
    return get_settings().resolve_toolkit_settings()


def _toolkit_provider(purpose: ProviderPurpose = "default", model_override: Optional[str] = None):
    ts = _toolkit_settings()
    cfg = ts.eval_llm if purpose == "eval" else ts.test_llm if purpose == "test" else ts.llm
    return get_provider(purpose=purpose, config_override=cfg, model_override=model_override)


@router.get("/status")
async def toolkit_status():
    """Return non-secret toolkit & provider configuration status."""
    cfg = _toolkit_settings()
    return {
        "version": __version__,
        "llm": cfg.llm.public_summary(),
        "eval_llm": cfg.eval_llm.public_summary(),
        "test_llm": cfg.test_llm.public_summary(),
        "supported_providers": list_supported_providers(),
        "vector_db_required": False,
    }


def _get_optimize_limit() -> str:
    return get_settings().rate_limit_optimize


def _get_analyze_limit() -> str:
    return get_settings().rate_limit_analyze


def _get_toolkit_read_limit() -> str:
    return get_settings().rate_limit_toolkit_read


def _get_execution_limit() -> str:
    return "5/minute"


def _provider_error_to_http(exc: ProviderError) -> HTTPException:
    headers = (
        {"Retry-After": str(max(1, math.ceil(exc.retry_after_seconds)))}
        if exc.retry_after_seconds is not None
        else None
    )
    return HTTPException(status_code=exc.status_code, detail=exc.message, headers=headers)


@router.post("/lint")
@limiter.limit(_get_toolkit_read_limit)
async def api_lint_prompt(request: Request, payload: LintRequest):
    """Run deterministic prompt linting (zero LLM calls)."""
    return lint_prompt(
        prompt=payload.prompt,
        objective=payload.objective,
        task_type=payload.task_type,
        declared_variables=payload.declared_variables,
        context_text=payload.context_text,
    ).model_dump()


@router.post("/build")
@limiter.limit(_get_optimize_limit)
async def api_build_prompt(request: Request, payload: BuildRequest):
    """Construct a structured prompt deterministically (optional LLM refinement)."""
    try:
        provider = (
            _toolkit_provider("default", model_override=payload.model_override)
            if payload.refine_with_llm
            else None
        )
        result = await build_prompt_async(
            requirements=payload.requirements,
            refine_with_llm=payload.refine_with_llm,
            model_override=payload.model_override,
            provider=provider,
        )
        return result.model_dump()
    except ProviderError as exc:
        raise _provider_error_to_http(exc)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/improve")
@limiter.limit(_get_optimize_limit)
async def api_improve_prompt(request: Request, payload: ImproveRequest):
    """Improve a prompt using the configured LLM provider while preserving intent."""
    try:
        result = await improve_prompt(
            prompt=payload.prompt,
            objective=payload.objective,
            task_type=payload.task_type,
            constraints_to_preserve=payload.constraints_to_preserve,
            declared_variables=payload.declared_variables,
            context_text=payload.context_text,
            provider=_toolkit_provider("default", model_override=payload.model_override),
            model_override=payload.model_override,
        )
        return result.model_dump()
    except ProviderError as exc:
        raise _provider_error_to_http(exc)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/evaluate")
@limiter.limit(_get_analyze_limit)
async def api_evaluate_prompt(request: Request, payload: EvaluateRequest):
    """Evaluate a prompt returning separate deterministic and model-assisted scores."""
    try:
        result = await evaluate_prompt(
            prompt=payload.prompt,
            objective=payload.objective,
            rubric_id=payload.rubric_id,
            custom_rubric=payload.custom_rubric,
            use_model=payload.use_model,
            provider=_toolkit_provider("eval", model_override=payload.model_override)
            if payload.use_model
            else None,
            model_override=payload.model_override,
            declared_variables=payload.declared_variables,
            context_text=payload.context_text,
        )
        return result.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/compare")
@limiter.limit(_get_execution_limit)
async def api_compare_prompts(request: Request, payload: CompareRequest):
    """Compare two or more prompt candidates structurally and optionally with test cases."""
    try:
        report = await compare_prompts(
            candidates=payload.candidates,
            objective=payload.objective,
            rubric_id=payload.rubric_id,
            use_model_eval=payload.use_model_eval,
            test_cases=payload.test_cases,
            eval_provider=_toolkit_provider("eval") if payload.use_model_eval else None,
            test_provider=_toolkit_provider("test") if payload.test_cases else None,
            temperature=payload.temperature,
            max_tokens=payload.max_tokens,
        )
        return report.model_dump()
    except ProviderError as exc:
        raise _provider_error_to_http(exc)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/test")
@limiter.limit(_get_execution_limit)
async def api_run_tests(request: Request, payload: TestRunRequest):
    """Run prompt test cases against the configured inference provider."""
    try:
        report = await run_prompt_tests(
            prompt=payload.prompt,
            test_cases=payload.test_cases,
            prompt_label=payload.prompt_label,
            system_prompt=payload.system_prompt,
            temperature=payload.temperature,
            max_tokens=payload.max_tokens,
            provider=_toolkit_provider("test", model_override=payload.model_override),
            model_override=payload.model_override,
        )
        return report.model_dump()
    except ProviderError as exc:
        raise _provider_error_to_http(exc)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/rubrics")
@limiter.limit(_get_toolkit_read_limit)
async def api_list_rubrics(request: Request):
    """List all versioned evaluation rubrics."""
    return {"rubrics": [r.model_dump() for r in list_rubrics()]}


@router.get("/templates")
@limiter.limit(_get_toolkit_read_limit)
async def api_list_templates(request: Request, category: Optional[str] = Query(default=None)):
    """List all versioned prompt templates."""
    items = list_templates(category=category)
    return {"count": len(items), "templates": [t.model_dump() for t in items]}


@router.post("/templates/render")
@limiter.limit(_get_toolkit_read_limit)
async def api_render_template(request: Request, payload: RenderTemplateRequest):
    """Validate variables and render a prompt template."""
    try:
        result = render_prompt_template(payload.template_id, payload.variables)
        return result.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/knowledge")
@limiter.limit(_get_toolkit_read_limit)
async def api_knowledge(
    request: Request,
    q: Optional[str] = Query(default=None),
    top_k: int = Query(default=5, ge=1, le=20),
):
    """Browse knowledge base documents or run lexical full-text search."""
    if q and q.strip():
        return {"query": q, "results": search_knowledge(q, top_k=top_k)}
    return {
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "category": d.category,
                "uri": d.uri,
                "summary": d.summary,
                "last_verified": d.last_verified,
            }
            for d in list_knowledge_docs()
        ]
    }


@router.get("/knowledge/sources")
@limiter.limit(_get_toolkit_read_limit)
async def api_knowledge_sources(request: Request):
    """Return authoritative source citations and verification dates."""
    return {"sources": [s.model_dump() for s in load_sources()]}


@router.get("/knowledge/{doc_id}")
@limiter.limit(_get_toolkit_read_limit)
async def api_knowledge_doc(request: Request, doc_id: str):
    """Fetch full content for a single knowledge base markdown document."""
    try:
        return get_knowledge_doc(doc_id).model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
