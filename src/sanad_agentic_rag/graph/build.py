"""How the graph is built: its steps and the edges between them. Nothing else lives here."""

from langgraph.graph import END, START, StateGraph

from sanad_agentic_rag.graph.nodes import (
    Context,
    State,
    after_lookup,
    after_plan,
    after_route,
    assemble,
    lookup,
    plan,
    researcher,
    route,
)

RESEARCHERS = ["quran_researcher", "hadith_researcher"]

builder = StateGraph(State, context_schema=Context)

builder.add_node("lookup", lookup)
builder.add_node("route", route)
# "plan" is already a key of the state, so the node needs another name.
builder.add_node("planner", plan)
for name in RESEARCHERS:
    builder.add_node(name, researcher)
builder.add_node("assemble", assemble)

builder.add_edge(START, "lookup")
builder.add_conditional_edges("lookup", after_lookup, ["route", "assemble"])
builder.add_conditional_edges("route", after_route, {"plan": "planner", "assemble": "assemble"})
builder.add_conditional_edges("planner", after_plan, RESEARCHERS)
for name in RESEARCHERS:
    builder.add_edge(name, "assemble")
builder.add_edge("assemble", END)

graph = builder.compile()
