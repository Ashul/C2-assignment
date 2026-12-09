"""LangGraph pipeline: route -> retrieve -> grade -> (rewrite once -> retrieve -> grade) -> answer | refuse."""
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agent import nodes, prompts


class AgentState(TypedDict, total=False):
    question: str
    team: str  # comes from the API key only
    route: str
    query: str
    hits: list
    sub_top: list
    grade: bool
    rewrites: int
    answer: str
    citations: list
    outcome: str


def _after_route(s: AgentState) -> str:
    return "retrieve" if s.get("route") == "retrieve" else "refuse"


def _after_grade(s: AgentState) -> str:
    if s.get("grade"):
        return "answer"
    return "rewrite" if s.get("rewrites", 0) < 1 else "refuse"


def build_graph():
    g = StateGraph(AgentState)
    for name in ("route", "retrieve", "grade", "rewrite", "answer", "refuse"):
        g.add_node(name, getattr(nodes, name))
    g.add_edge(START, "route")
    g.add_conditional_edges("route", _after_route, {"retrieve": "retrieve", "refuse": "refuse"})
    g.add_edge("retrieve", "grade")
    g.add_conditional_edges("grade", _after_grade,
                            {"answer": "answer", "rewrite": "rewrite", "refuse": "refuse"})
    g.add_edge("rewrite", "retrieve")
    g.add_edge("answer", END)
    g.add_edge("refuse", END)
    return g.compile()


_graph = None


def run_agent(question: str, principal) -> dict[str, Any]:
    """Run the agent for an authenticated principal. The team is taken from the principal only."""
    global _graph
    if _graph is None:
        _graph = build_graph()
    st = _graph.invoke({"question": question, "team": principal.team})
    refused = st.get("outcome") != "ok"
    return {"answer": prompts.REFUSAL if refused else st["answer"],
            "citations": [] if refused else st.get("citations", []),
            "refused": refused, "outcome": st.get("outcome", "refused"),
            "rewrites": st.get("rewrites", 0)}
