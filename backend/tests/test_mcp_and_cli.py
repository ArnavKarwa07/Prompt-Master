"""Tests for MCP server protocol surface, Streamable HTTP auth, CLI, and Agent Skill."""
import json
from pathlib import Path
import re
import subprocess
import sys

import httpx
import pytest
import yaml

from promptmaster.cli.main import main as cli_main
from promptmaster.mcp_server.server import BearerAuthASGIMiddleware, create_mcp_server

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SKILL_DIR = REPO_ROOT / ".agents" / "skills" / "prompt-master"


# ============ MCP Server Discovery & Tools ============

@pytest.mark.asyncio
async def test_mcp_server_discovers_tools_resources_and_prompts():
    server = create_mcp_server()
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    for required in (
        "lint_prompt",
        "build_prompt",
        "improve_prompt",
        "evaluate_prompt",
        "compare_prompts",
        "run_prompt_tests",
        "render_prompt_template",
        "list_prompt_templates",
        "search_knowledge",
    ):
        assert required in tool_names

    resources = await server.list_resources()
    uris = {str(r.uri) for r in resources}
    assert "promptmaster://rubrics" in uris
    assert "promptmaster://templates" in uris
    assert "promptmaster://sources" in uris
    assert "promptmaster://knowledge/context-engineering" in uris
    assert len(uris) >= 10

    prompts = await server.list_prompts()
    prompt_names = {p.name for p in prompts}
    for required_prompt in (
        "review_prompt",
        "build_prompt_from_requirements",
        "compare_prompt_candidates",
        "evaluate_agent_system_prompt",
        "design_tool_spec",
        "review_context_architecture",
    ):
        assert required_prompt in prompt_names


@pytest.mark.asyncio
async def test_mcp_tools_static_and_unconfigured_provider():
    server = create_mcp_server()

    def _data(res):
        if res.structured_content is not None:
            return res.structured_content
        return json.loads(res.content[0].text)

    # lint_prompt works without LLM
    lint_data = _data(await server.call_tool("lint_prompt", {"prompt": "do stuff"}))
    assert lint_data["evaluation_type"] == "deterministic"
    assert lint_data["issue_count"] >= 1

    # build_prompt works without LLM
    built = _data(
        await server.call_tool(
            "build_prompt",
            {"objective": "Summarize PR diffs", "output_format": "3 bullets"},
        )
    )
    assert "## Objective" in built["prompt"]
    assert built["used_llm_refinement"] is False

    # list_prompt_templates & render_prompt_template
    tmpl_list = _data(await server.call_tool("list_prompt_templates", {}))
    assert tmpl_list["count"] >= 14

    rendered = _data(
        await server.call_tool(
            "render_prompt_template",
            {"template_id": "general_task", "variables": {"objective": "Draft RFC"}},
        )
    )
    assert "Draft RFC" in rendered["rendered_prompt"]

    # evaluate_prompt returns deterministic + warning when no LLM configured
    ev = _data(
        await server.call_tool(
            "evaluate_prompt",
            {"prompt": "Extract JSON vendor field from invoice.", "use_model": True},
        )
    )
    assert ev["model_score"] is None
    assert ev["warning"]

    # improve_prompt returns structured config error when no LLM configured
    imp = _data(await server.call_tool("improve_prompt", {"prompt": "summarize this"}))
    assert imp.get("code") == "provider_not_configured"

    # search_knowledge works without LLM or vector DB
    kb_res = _data(await server.call_tool("search_knowledge", {"query": "prompt injection"}))
    assert len(kb_res["results"]) >= 1

    # Invalid/missing arguments raise ToolError cleanly with actionable message
    from mcp.server.mcpserver.exceptions import ToolError

    with pytest.raises(ToolError, match="Missing required"):
        await server.call_tool("render_prompt_template", {"template_id": "structured_extraction", "variables": {}})

    with pytest.raises(ToolError, match="Unknown rubric"):
        await server.call_tool("evaluate_prompt", {"prompt": "test prompt", "rubric_id": "nonexistent"})

    with pytest.raises(ToolError, match="at least two"):
        await server.call_tool(
            "compare_prompts",
            {"candidates": [{"label": "A", "prompt": "only one"}], "objective": "test"},
        )

    with pytest.raises(ToolError, match="maximum allowed length"):
        await server.call_tool("lint_prompt", {"prompt": "x" * 60000})


@pytest.mark.asyncio
async def test_mcp_bearer_auth_middleware():
    async def dummy_app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": b'{"ok":true}'})

    wrapped = BearerAuthASGIMiddleware(dummy_app, token="secret-token-123")
    transport = httpx.ASGITransport(app=wrapped)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Health endpoint bypasses auth
        assert (await client.get("/health")).status_code == 200
        # Missing token -> 401
        assert (await client.post("/mcp")).status_code == 401
        # Wrong token -> 403
        assert (await client.post("/mcp", headers={"Authorization": "Bearer wrong"})).status_code == 403
        # Valid token -> 200
        assert (await client.post("/mcp", headers={"Authorization": "Bearer secret-token-123"})).status_code == 200


# ============ CLI ============

def test_cli_lint_and_templates(capsys):
    with pytest.raises(SystemExit) as exc_ok:
        cli_main(["lint", "Summarize the release notes in 3 concise bullets for engineers.", "--json"])
    assert exc_ok.value.code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["evaluation_type"] == "deterministic"

    with pytest.raises(SystemExit) as exc_fail:
        cli_main(["lint", "hi", "--fail-on-issues"])
    assert exc_fail.value.code == 1
    capsys.readouterr()

    with pytest.raises(SystemExit) as exc_tmpl:
        cli_main(["templates", "--json"])
    assert exc_tmpl.value.code == 0
    templates = json.loads(capsys.readouterr().out)
    assert len(templates) >= 14


# ============ Agent Skill Spec Compliance ============

def test_agent_skill_frontmatter_and_references_valid():
    skill_md = SKILL_DIR / "SKILL.md"
    assert skill_md.exists()

    text = skill_md.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    parts = text.split("---", 2)
    assert len(parts) >= 3
    meta = yaml.safe_load(parts[1])

    allowed_keys = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
    assert set(meta.keys()).issubset(allowed_keys)
    assert meta["name"] == SKILL_DIR.name == "prompt-master"
    assert re.match(r"^[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?$", meta["name"])
    assert 1 <= len(meta["description"]) <= 1024
    assert "Do not activate" in meta["description"]

    # Check every referenced file exists
    for ref in re.findall(r"\((references/[a-z0-9-]+\.md)\)", parts[2]):
        assert (SKILL_DIR / ref).exists(), f"Missing reference: {ref}"

    # Verify standalone validate_prompt.py runs cleanly
    script = SKILL_DIR / "scripts" / "validate_prompt.py"
    assert script.exists()
    proc = subprocess.run(
        [sys.executable, str(script), "Summarize the article in 3 bullets.", "--json"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["evaluation_type"] == "deterministic"
