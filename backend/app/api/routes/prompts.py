"""
Prompt Routes
API endpoints for prompt optimization, quick routing analysis, and agent listing.
"""
import logging
import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from app.agents import AGENT_REGISTRY
from app.api.models import (
    AgentInfo,
    AgentsListResponse,
    OptimizePromptRequest,
    OptimizePromptResponse,
    RoutingInfo,
)
from app.api.routes._helpers import is_missing_user_id_column_error, verify_project_owner
from app.core.auth import ClerkUser, get_optional_user
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import validate_uuid
from app.core.supabase_client import SupabaseService, get_optional_supabase_service
from app.graph import run_prompt_optimization

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/prompts", tags=["prompts"])


def _get_optimize_limit() -> str:
    return get_settings().rate_limit_optimize


def _get_analyze_limit() -> str:
    return get_settings().rate_limit_analyze


@router.post("/optimize", response_model=OptimizePromptResponse)
@limiter.limit(_get_optimize_limit)
async def optimize_prompt(
    request: Request,
    payload: OptimizePromptRequest,
    user: Optional[ClerkUser] = Depends(get_optional_user),
    supabase: Optional[SupabaseService] = Depends(get_optional_supabase_service),
):
    """Optimize a prompt using the multi-agent LangGraph StateGraph workflow.

    - **Guest Mode**: No authentication or database required; results are not stored.
    - **Authenticated Mode**: Optionally grounds with project files and saves history.
    """
    settings = get_settings()
    verified_project_id: Optional[str] = None

    # Enforce strict project ownership BEFORE retrieval or optimization
    if user and payload.project_id:
        project_uuid = validate_uuid(payload.project_id, field_name="project_id")
        if supabase is None:
            raise HTTPException(
                status_code=503,
                detail="Database service is not configured for project access.",
            )
        try:
            project = await verify_project_owner(supabase, project_uuid, user.id)
        except ValueError:
            raise HTTPException(status_code=500, detail="Database configuration error.")
        verified_project_id = project["id"]

    # Run the multi-agent optimization graph
    result = await run_prompt_optimization(
        prompt=payload.prompt,
        goal=payload.goal,
        force_agent=payload.force_agent,
        use_rag=True,
        user_id=user.id if user else None,
        project_id=verified_project_id,
    )

    # Return proper HTTP status codes when the LLM pipeline failed
    if result.get("error"):
        status_code = result.get("error_status_code") or 502
        retry_after = result.get("error_retry_after")
        headers = (
            {"Retry-After": str(max(1, math.ceil(retry_after)))}
            if retry_after is not None
            else None
        )
        raise HTTPException(status_code=status_code, detail=result["error"], headers=headers)

    # Persist history for authenticated users (best-effort, non-fatal)
    history_saved = False
    if user and supabase is not None:
        try:
            try:
                await supabase.save_prompt_history_v2(
                    user_id=user.id,
                    prompt_text=payload.prompt,
                    agent_used=result["agent"],
                    score=result["score"],
                    optimized_prompt=result["optimized_prompt"],
                    project_id=verified_project_id,
                    user_email=user.email or "",
                )
                history_saved = True
                try:
                    await supabase.enforce_global_prompt_cap_v2(
                        user.id, settings.max_history_per_user
                    )
                except Exception as cap_err:
                    logger.warning("Failed to enforce history cap (%s)", type(cap_err).__name__)
            except Exception as v2_err:
                if is_missing_user_id_column_error(v2_err) and verified_project_id:
                    # Fallback for v1 schema without user_id column on prompt_history
                    await supabase.save_prompt_history(
                        project_id=verified_project_id,
                        prompt_text=payload.prompt,
                        agent_used=result["agent"],
                        score=result["score"],
                        optimized_prompt=result["optimized_prompt"],
                    )
                    history_saved = True
                else:
                    raise
        except ValueError:
            logger.warning("Failed to save prompt history due to DB authentication error")
        except Exception as e:
            logger.error("Failed to save prompt history (%s)", type(e).__name__)

    return OptimizePromptResponse(
        original_prompt=result["prompt"],
        goal=result["goal"],
        agent=result["agent"],
        routing=RoutingInfo(
            confidence=result["routing"]["confidence"],
            reasoning=result["routing"]["reasoning"],
        ),
        score=result["score"],
        rubric_breakdown=result.get("rubric_breakdown"),
        rubric_weights=result.get("rubric_weights"),
        feedback=result["feedback"],
        optimized_prompt=result["optimized_prompt"],
        retrieval_mode=result.get("retrieval_mode"),
        context_files_used=result.get("context_files_used") or [],
        history_saved=history_saved,
        error=None,
    )


@router.get("/agents", response_model=AgentsListResponse)
async def list_agents():
    """List all available specialized agents and their scoring rubrics."""
    agents = []
    for name, cls in AGENT_REGISTRY.items():
        agent_instance = cls()
        agents.append(
            AgentInfo(
                name=name,
                description=agent_instance.description,
                rubric=agent_instance.rubric,
            )
        )
    return AgentsListResponse(agents=agents)


@router.post("/analyze-only")
@limiter.limit(_get_analyze_limit)
async def analyze_prompt(
    request: Request,
    payload: OptimizePromptRequest,
    user: Optional[ClerkUser] = Depends(get_optional_user),
):
    """Quick routing classification without full prompt optimization."""
    from app.graph.supervisor import get_supervisor

    supervisor = get_supervisor()
    routing = await supervisor.classify(payload.prompt, payload.goal)
    if routing.get("error_code"):
        status_code = routing.get("status_code") or 502
        retry_after = routing.get("retry_after_seconds")
        headers = (
            {"Retry-After": str(max(1, math.ceil(retry_after)))}
            if retry_after is not None
            else None
        )
        raise HTTPException(
            status_code=status_code,
            detail=routing["reasoning"],
            headers=headers,
        )

    return {
        "prompt": payload.prompt,
        "goal": payload.goal,
        "recommended_agent": routing["agent"],
        "confidence": routing["confidence"],
        "reasoning": routing["reasoning"],
    }
