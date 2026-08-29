"""The per-college LangGraph: load -> research -> extract_facts -> synthesize+gate -> render -> finalize.

Each node updates the ledger, so a killed run resumes exactly where it stopped
(run.py skips colleges already 'done').
"""
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

import ledger
from render import render_page, write_page
from research import research
from synthesis import extract_facts, synthesize_gated


class CollegeState(TypedDict, total=False):
    college: dict
    evidence: dict
    facts: list[dict]
    content: dict
    tier: str
    page_path: str
    error: str


def node_research(state: CollegeState) -> dict[str, Any]:
    ev = research(state["college"])
    ledger.upsert(state["college"]["crm_id"], status="researched",
                  n_evidence=len(ev["pages"]))
    return {"evidence": ev}


def node_facts(state: CollegeState) -> dict[str, Any]:
    facts = extract_facts(state["evidence"])
    if not facts:
        return {"error": "no verifiable facts"}
    return {"facts": facts}


def node_synthesize(state: CollegeState) -> dict[str, Any]:
    content, tier = synthesize_gated(state["college"], state["facts"])
    ledger.upsert(state["college"]["crm_id"], status="synthesized",
                  tier=tier, n_usecases=len(content.get("use_cases", [])))
    return {"content": content, "tier": tier}


def node_render(state: CollegeState) -> dict[str, Any]:
    html_out = render_page(state["college"], state["content"], state["facts"], state["tier"])
    path = write_page(state["college"], html_out)
    ledger.upsert(state["college"]["crm_id"], status="done", page_path=path)
    return {"page_path": path}


def _route_after_facts(state: CollegeState) -> str:
    return "fail" if state.get("error") else "synthesize"


def node_fail(state: CollegeState) -> dict[str, Any]:
    ledger.upsert(state["college"]["crm_id"], status="failed",
                  error=state.get("error", "unknown"))
    return {}


def build_graph():
    g = StateGraph(CollegeState)
    g.add_node("research", node_research)
    g.add_node("facts", node_facts)
    g.add_node("synthesize", node_synthesize)
    g.add_node("render", node_render)
    g.add_node("fail", node_fail)
    g.set_entry_point("research")
    g.add_edge("research", "facts")
    g.add_conditional_edges("facts", _route_after_facts,
                            {"synthesize": "synthesize", "fail": "fail"})
    g.add_edge("synthesize", "render")
    g.add_edge("render", END)
    g.add_edge("fail", END)
    return g.compile()
