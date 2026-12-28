"""
Prompt Master Backend
Main FastAPI application entry point.
"""
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

# Load backend/.env before importing app.core.config (never overrides real os.environ).
load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)

from app.agents import AGENT_REGISTRY  # noqa: E402
from app.api import history_router, projects_router, prompts_router, toolkit_router  # noqa: E402
from app.api.models import HealthResponse  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler for startup/shutdown events."""
    cfg = get_settings()
    logger.info(
        "Prompt Master API starting - %d agents loaded (llm=%s, supabase=%s, clerk=%s, embeddings=%s)",
        len(AGENT_REGISTRY),
        cfg.is_llm_configured,
        cfg.is_supabase_configured,
        cfg.is_clerk_configured,
        cfg.is_embedding_configured,
    )
    if not cfg.is_llm_configured:
        logger.warning(
            "No LLM provider is configured; AI-assisted endpoints will return 503. "
            "Set GEMINI_API_KEY (recommended), OPENROUTER_API_KEY, GROQ_API_KEY, or LLM_PROVIDER=ollama."
        )
    if not cfg.debug and any(
        "localhost" in origin.lower() or "127.0.0.1" in origin
        for origin in cfg.cors_origins_list
    ):
        logger.warning(
            "CORS_ORIGINS includes localhost/127.0.0.1 while DEBUG=false; "
            "restrict CORS_ORIGINS to production domains before deploying publicly."
        )
    if cfg.is_clerk_configured and (
        not cfg.clerk_issuer or not cfg.clerk_authorized_parties_list
    ):
        logger.warning(
            "Clerk authentication is configured without CLERK_ISSUER and/or CLERK_AUTHORIZED_PARTIES; "
            "set both in production to enforce strict issuer and azp verification."
        )
    if not cfg.is_supabase_configured:
        logger.warning("Supabase is not configured; authenticated project/history features are disabled.")
    if not cfg.is_embedding_configured:
        logger.info("No embedding provider configured; RAG will use TF-IDF cosine similarity fallback.")

    yield

    logger.info("Prompt Master API shutting down")
    try:
        from app.services.embeddings import EmbeddingService

        await EmbeddingService.close_shared_clients()
    except Exception as exc:
        logger.warning("Failed closing embedding HTTP clients (%s)", type(exc).__name__)
    try:
        from promptmaster.providers.openai_compat import close_shared_clients

        await close_shared_clients()
    except ImportError:
        pass
    except Exception as exc:
        logger.warning("Failed closing LLM HTTP clients (%s)", type(exc).__name__)


app = FastAPI(
    title="Prompt Master API",
    description="LLM Engineering Toolkit API (deterministic linting, construction, evaluation, experiments, templates, and optional workspace features).",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    openapi_url="/openapi.json" if settings.debug else None,
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Prevent leaking internal stack traces or secrets on unhandled exceptions."""
    logger.error("Unhandled error on %s %s (%s)", request.method, request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal server error occurred."},
    )


# CORS (configured via CORS_ORIGINS env var)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],
)


# Registered after CORSMiddleware so it executes outermost (LIFO in Starlette).
@app.middleware("http")
async def health_check_middleware(request: Request, call_next):
    """Allow unrestricted read-only access to public informational endpoints."""
    public_paths = ("/health", "/")
    if request.url.path in public_paths:
        if request.method == "OPTIONS":
            return JSONResponse(
                content={},
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
                    "Access-Control-Allow-Headers": "Accept, User-Agent",
                },
            )
        if request.method in ("GET", "HEAD"):
            response = await call_next(request)
            response.headers["Access-Control-Allow-Origin"] = "*"
            response.headers["Access-Control-Allow-Methods"] = "GET, HEAD, OPTIONS"
            return response

    return await call_next(request)

# API routers
app.include_router(toolkit_router, prefix="/api/v1")
app.include_router(prompts_router, prefix="/api/v1")
app.include_router(projects_router, prefix="/api/v1")
app.include_router(history_router, prefix="/api/v1")


@app.get("/", tags=["root"])
async def root():
    """Root endpoint with API information."""
    cfg = get_settings()
    return {
        "name": "Prompt Master API",
        "version": "2.0.0",
        "docs": "/docs" if cfg.debug else None,
        "health": "/health",
        "toolkit": "/api/v1/toolkit/status",
    }


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check():
    """Health check endpoint with non-secret service configuration flags."""
    cfg = get_settings()
    return HealthResponse(
        status="healthy",
        version="2.0.0",
        agents_available=list(AGENT_REGISTRY.keys()),
        services={
            "llm_configured": cfg.is_llm_configured,
            "supabase_configured": cfg.is_supabase_configured,
            "clerk_configured": cfg.is_clerk_configured,
            "embeddings_configured": cfg.is_embedding_configured,
        },
    )


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run(
        "app.main:app",
        host=cfg.host,
        port=cfg.port,
        reload=cfg.debug,
    )
