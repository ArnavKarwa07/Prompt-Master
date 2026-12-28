"""
API Models
Pydantic models for API request/response schemas.
"""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ============ Request Models ============

class OptimizePromptRequest(BaseModel):
    """Request to optimize a prompt."""

    prompt: str = Field(..., min_length=1, max_length=10000, description="The prompt to optimize")
    goal: str = Field(..., min_length=1, max_length=1000, description="What the user wants to achieve")
    force_agent: Optional[Literal["coding", "creative", "analyst", "general"]] = Field(
        None, description="Force a specific agent instead of auto-routing"
    )
    project_id: Optional[str] = Field(
        None, description="Project UUID for context retrieval and history (authenticated users only)"
    )

    @field_validator("prompt", "goal")
    @classmethod
    def must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty or whitespace only")
        return stripped


class CreateProjectRequest(BaseModel):
    """Request to create a new project."""

    name: str = Field(..., min_length=1, max_length=100, description="Project name")

    @field_validator("name")
    @classmethod
    def must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Project name must not be empty or whitespace only")
        return stripped


class UploadContextRequest(BaseModel):
    """Request metadata for uploading context files."""

    project_id: str = Field(..., description="Project to add context to")


# ============ Response Models ============

class RoutingInfo(BaseModel):
    """Information about agent routing decision."""

    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str


class OptimizePromptResponse(BaseModel):
    """Response from prompt optimization."""

    original_prompt: str
    goal: str
    agent: str
    routing: RoutingInfo
    score: int = Field(..., ge=0, le=100)
    rubric_breakdown: Optional[dict[str, int]] = None
    rubric_weights: Optional[dict[str, int]] = None
    feedback: str
    optimized_prompt: str
    retrieval_mode: Optional[str] = None
    context_files_used: list[str] = Field(default_factory=list)
    history_saved: bool = False
    error: Optional[str] = None


class ProjectResponse(BaseModel):
    """Project data response."""

    id: str
    name: str
    created_at: Optional[datetime] = None


class ProjectListResponse(BaseModel):
    """List of projects response."""

    projects: list[ProjectResponse]


class ProjectFileItem(BaseModel):
    """Metadata for a single uploaded context file."""

    name: str
    size: int = 0
    created_at: Optional[str] = None
    path: str


class ProjectFilesResponse(BaseModel):
    """List of files in a project."""

    files: list[ProjectFileItem]


class UploadContextResponse(BaseModel):
    """Result from uploading and ingesting a context file."""

    message: str
    storage_path: str
    filename: str
    chunks_created: int = 0
    vectors_stored: int = 0
    status: str = "processed"
    retrieval_mode: str = "tfidf_fallback"


class PromptHistoryItem(BaseModel):
    """Single prompt history entry."""

    id: str
    prompt_text: str
    agent_used: str
    score: int
    optimized_prompt: Optional[str] = None
    created_at: Optional[datetime] = None
    project_name: Optional[str] = None


class PromptHistoryResponse(BaseModel):
    """Prompt history response."""

    history: list[PromptHistoryItem]


class AgentInfo(BaseModel):
    """Information about an available agent."""

    name: str
    description: str
    rubric: Optional[dict[str, dict]] = None


class AgentsListResponse(BaseModel):
    """List of available agents."""

    agents: list[AgentInfo]


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    agents_available: list[str]
    services: Optional[dict[str, bool]] = None
