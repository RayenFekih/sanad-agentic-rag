"""How the graph is built: its steps and the edges between them. Nothing else lives here."""

from langgraph.graph import END, START, StateGraph

from sanad_agentic_rag.graph.nodes import (
    Context,
    State,
    after_lookup,
    after_retrieve,
    after_route,
    after_select,
    assemble,
    lookup,
    retrieve,
    route,
    select,
)

builder = StateGraph(State, context_schema=Context)

builder.add_node("lookup", lookup)
builder.add_node("route", route)
builder.add_node("retrieve", retrieve)
builder.add_node("select", select)
builder.add_node("assemble", assemble)

builder.add_edge(START, "lookup")
builder.add_conditional_edges("lookup", after_lookup, ["route", "assemble"])
builder.add_conditional_edges("route", after_route, ["retrieve", "assemble"])
builder.add_conditional_edges("retrieve", after_retrieve, ["select", "assemble"])
builder.add_conditional_edges("select", after_select, ["select", "assemble"])
builder.add_edge("assemble", END)

graph = builder.compile()
