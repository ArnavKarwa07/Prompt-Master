"""Agents module exports."""
from app.agents.base_agent import BaseAgent, AgentState, AgentResponse
from app.agents.coding_agent import CodingAgent
from app.agents.creative_agent import CreativeAgent
from app.agents.analyst_agent import AnalystAgent
from app.agents.general_agent import GeneralAgent

__all__ = [
    "BaseAgent",
    "AgentState",
    "AgentResponse",
    "CodingAgent",
    "CreativeAgent",
    "AnalystAgent",
    "GeneralAgent",
]

# Agent registry for easy lookup
AGENT_REGISTRY = {
    "coding": CodingAgent,
    "creative": CreativeAgent,
    "analyst": AnalystAgent,
    "general": GeneralAgent,
}


_agent_cache: dict[str, BaseAgent] = {}


def get_agent(agent_type: str) -> BaseAgent:
    """Get a cached singleton agent instance by type."""
    key = agent_type.lower()
    if key not in AGENT_REGISTRY:
        key = "general"
    if key not in _agent_cache:
        _agent_cache[key] = AGENT_REGISTRY[key]()
    return _agent_cache[key]


def clear_agent_cache() -> None:
    """Clear cached singleton agent instances (useful for tests)."""
    _agent_cache.clear()


def get_all_agents() -> dict[str, BaseAgent]:
    """Get all cached agent instances."""
    return {name: get_agent(name) for name in AGENT_REGISTRY}
