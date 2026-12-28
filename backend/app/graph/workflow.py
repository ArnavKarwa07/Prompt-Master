"""
LangGraph Workflow
Defines the multi-agent prompt optimization StateGraph with supervisor routing,
RAG context retrieval, and conditional agent dispatch powered directly by
``promptmaster.providers``.
"""
import asyncio
from typing import Optional, TypedDict

from langgraph.graph import END, StateGraph

from app.agents import AGENT_REGISTRY, AgentState, get_agent
from app.graph.rag_node import get_rag_node
from app.graph.supervisor import get_supervisor


class GraphState(TypedDict):
    """State flowing through the prompt optimization workflow."""

    # Input
    prompt: str
    goal: str
    force_agent: Optional[str]
    use_rag: bool
    user_id: Optional[str]
    project_id: Optional[str]

    # Routing
    selected_agent: Optional[str]
    routing_confidence: Optional[float]
    routing_reasoning: Optional[str]

    # RAG & Context
    rag_context: Optional[str]
    project_context: Optional[str]
    retrieval_mode: Optional[str]
    kb_retrieval_mode: Optional[str]
    project_retrieval_mode: Optional[str]
    context_files_used: Optional[list[str]]

    # Output
    score: Optional[int]
    rubric_breakdown: Optional[dict[str, int]]
    rubric_weights: Optional[dict[str, int]]
    feedback: Optional[str]
    optimized_prompt: Optional[str]
    error: Optional[str]
    error_code: Optional[str]
    error_status_code: Optional[int]
    error_retry_after: Optional[float]


async def supervisor_node(state: GraphState) -> GraphState:
    """Route to a manually forced agent or classify with the supervisor LLM."""
    force_agent = state.get("force_agent")
    if force_agent and force_agent in AGENT_REGISTRY:
        return {
            **state,
            "selected_agent": force_agent,
            "routing_confidence": 1.0,
            "routing_reasoning": "Agent manually selected by user",
            "error_code": None,
        }

    supervisor = get_supervisor()
    result = await supervisor.classify(state["prompt"], state["goal"])
    error_code = result.get("error_code")

    updates: dict = {
        "selected_agent": result["agent"],
        "routing_confidence": result["confidence"],
        "routing_reasoning": result["reasoning"],
        "error_code": error_code,
    }
    if error_code:
        updates.update(
            {
                "score": 0,
                "feedback": result["reasoning"],
                "optimized_prompt": state["prompt"],
                "error": result["reasoning"],
                "error_status_code": result.get("status_code") or 502,
                "error_retry_after": result.get("retry_after_seconds"),
            }
        )
    return {**state, **updates}


async def rag_node(state: GraphState) -> GraphState:
    """Fetch prompt engineering KB context and optional project file context concurrently."""
    if not state.get("use_rag", True):
        return {
            **state,
            "rag_context": "",
            "project_context": "",
            "retrieval_mode": "disabled",
            "kb_retrieval_mode": "disabled",
            "project_retrieval_mode": "disabled",
            "context_files_used": [],
        }

    rag = get_rag_node()
    agent_type = state.get("selected_agent") or "general"
    has_user = state.get("user_id") is not None
    has_project = bool(state.get("user_id") and state.get("project_id"))

    # Skip KB embedding API call if knowledge_vectors is empty (cached check).
    use_kb_db = False
    if has_user and rag.embedding_service.is_available and rag.supabase is not None:
        use_kb_db = await rag.supabase.has_knowledge_vectors()

    kb_coro = rag.get_relevant_context_with_mode(
        prompt=state["prompt"],
        goal=state["goal"],
        agent_type=agent_type,
        use_database=use_kb_db,
    )

    if has_project:
        proj_coro = rag.get_project_context(
            user_id=state["user_id"],  # type: ignore[arg-type]
            project_id=state["project_id"],  # type: ignore[arg-type]
            prompt=state["prompt"],
            goal=state["goal"],
        )
        (kb_context, kb_mode), (project_context, project_mode, files_used) = await asyncio.gather(
            kb_coro, proj_coro
        )
    else:
        kb_context, kb_mode = await kb_coro
        project_context, project_mode, files_used = "", "none", []

    effective_mode = project_mode if project_mode != "none" else kb_mode

    return {
        **state,
        "rag_context": kb_context,
        "project_context": project_context,
        "retrieval_mode": effective_mode,
        "kb_retrieval_mode": kb_mode,
        "project_retrieval_mode": project_mode,
        "context_files_used": files_used,
    }


async def _run_agent_node(agent_type: str, state: GraphState) -> GraphState:
    """Execute the specified specialized agent and merge its outputs into GraphState."""
    agent = get_agent(agent_type)
    agent_state: AgentState = {
        "prompt": state["prompt"],
        "goal": state["goal"],
        "context": None,
        "agent_type": agent_type,
        "score": None,
        "rubric_breakdown": None,
        "rubric_weights": None,
        "feedback": None,
        "optimized_prompt": None,
        "rag_context": state.get("rag_context"),
        "project_context": state.get("project_context"),
        "error": None,
        "error_status_code": None,
        "error_retry_after": None,
    }
    result = await agent.evaluate(agent_state)
    return {
        **state,
        "score": result.get("score"),
        "rubric_breakdown": result.get("rubric_breakdown"),
        "rubric_weights": result.get("rubric_weights"),
        "feedback": result.get("feedback"),
        "optimized_prompt": result.get("optimized_prompt"),
        "error": result.get("error"),
        "error_status_code": result.get("error_status_code"),
        "error_retry_after": result.get("error_retry_after"),
    }


async def coding_agent_node(state: GraphState) -> GraphState:
    return await _run_agent_node("coding", state)


async def creative_agent_node(state: GraphState) -> GraphState:
    return await _run_agent_node("creative", state)


async def analyst_agent_node(state: GraphState) -> GraphState:
    return await _run_agent_node("analyst", state)


async def general_agent_node(state: GraphState) -> GraphState:
    return await _run_agent_node("general", state)


_AGENT_NODES = {
    "coding_agent": coding_agent_node,
    "creative_agent": creative_agent_node,
    "analyst_agent": analyst_agent_node,
    "general_agent": general_agent_node,
}


def route_after_supervisor(state: GraphState) -> str:
    """Short-circuit straight to END when supervisor reports an error."""
    if state.get("error_code"):
        return END
    return "rag"


def route_to_agent(state: GraphState) -> str:
    """Route to the selected specialized agent node (defaults safely to general)."""
    agent = (state.get("selected_agent") or "general").lower()
    if agent not in AGENT_REGISTRY:
        agent = "general"
    return f"{agent}_agent"


def build_graph() -> StateGraph:
    """Build the multi-agent prompt optimization LangGraph StateGraph.

    Flow: supervisor -> (END on error | rag -> conditional_edge(coding|creative|analyst|general) -> END)
    """
    workflow = StateGraph(GraphState)

    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("rag", rag_node)
    for node_name, node_fn in _AGENT_NODES.items():
        workflow.add_node(node_name, node_fn)

    workflow.set_entry_point("supervisor")
    workflow.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {"rag": "rag", END: END},
    )
    workflow.add_conditional_edges(
        "rag",
        route_to_agent,
        {node_name: node_name for node_name in _AGENT_NODES},
    )
    for node_name in _AGENT_NODES:
        workflow.add_edge(node_name, END)

    return workflow


_compiled_graph = None


def get_graph():
    """Return the compiled singleton LangGraph workflow."""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph().compile()
    return _compiled_graph


async def run_prompt_optimization(
    prompt: str,
    goal: str,
    force_agent: Optional[str] = None,
    use_rag: bool = True,
    user_id: Optional[str] = None,
    project_id: Optional[str] = None,
) -> dict:
    """Run the complete LangGraph prompt optimization workflow."""
    initial_state: GraphState = {
        "prompt": prompt,
        "goal": goal,
        "force_agent": force_agent,
        "use_rag": use_rag,
        "user_id": user_id,
        "project_id": project_id,
        "selected_agent": None,
        "routing_confidence": None,
        "routing_reasoning": None,
        "rag_context": None,
        "project_context": None,
        "retrieval_mode": None,
        "kb_retrieval_mode": None,
        "project_retrieval_mode": None,
        "context_files_used": None,
        "score": None,
        "rubric_breakdown": None,
        "rubric_weights": None,
        "feedback": None,
        "optimized_prompt": None,
        "error": None,
        "error_code": None,
        "error_status_code": None,
        "error_retry_after": None,
    }

    graph = get_graph()
    result = await graph.ainvoke(initial_state)

    return {
        "prompt": result["prompt"],
        "goal": result["goal"],
        "agent": result["selected_agent"],
        "routing": {
            "confidence": result["routing_confidence"],
            "reasoning": result["routing_reasoning"],
        },
        "score": result["score"],
        "rubric_breakdown": result.get("rubric_breakdown"),
        "rubric_weights": result.get("rubric_weights"),
        "feedback": result["feedback"],
        "optimized_prompt": result["optimized_prompt"],
        "retrieval_mode": result.get("retrieval_mode"),
        "kb_retrieval_mode": result.get("kb_retrieval_mode"),
        "project_retrieval_mode": result.get("project_retrieval_mode"),
        "context_files_used": result.get("context_files_used") or [],
        "error": result.get("error"),
        "error_code": result.get("error_code"),
        "error_status_code": result.get("error_status_code"),
        "error_retry_after": result.get("error_retry_after"),
    }
