"""
Prompt Master — Reusable LLM Engineering Toolkit.

Core domain package independent of FastAPI, Next.js, Supabase, and Clerk.
Powers the MCP server, CLI, Agent Skill helper, and Web Playground API.
"""

__version__ = "2.0.0"

from promptmaster.analysis.linter import lint_prompt
from promptmaster.construction.builder import build_prompt
from promptmaster.evaluation.engine import evaluate_prompt
from promptmaster.experiments.compare import compare_prompts
from promptmaster.experiments.runner import run_prompt_tests
from promptmaster.optimization.optimizer import improve_prompt
from promptmaster.templates.catalog import get_template, list_templates
from promptmaster.templates.renderer import render_prompt_template

__all__ = [
    "__version__",
    "lint_prompt",
    "build_prompt",
    "improve_prompt",
    "evaluate_prompt",
    "compare_prompts",
    "run_prompt_tests",
    "list_templates",
    "get_template",
    "render_prompt_template",
]
