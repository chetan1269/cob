from langgraph.graph import StateGraph, START, END
from app.graph.state import AgentState
from app.graph.nodes import (
    classify_node,
    decision_engine_node,
    process_sop3_node,
    check_trigger_node,
    flow_a_node,
    flow_b_node,
    out_node
)
from app.graph.routes import route_after_decision, route_flow

def build_graph():
    """
    Constructs and compiles the LangGraph agent.
    """
    builder = StateGraph(AgentState)

    # 1. Add Nodes
    builder.add_node("classify_node", classify_node)
    builder.add_node("decision_engine_node", decision_engine_node)
    builder.add_node("process_sop3_node", process_sop3_node)
    builder.add_node("check_trigger_node", check_trigger_node)
    builder.add_node("flow_a_node", flow_a_node)
    builder.add_node("flow_b_node", flow_b_node)
    builder.add_node("out_node", out_node)

    # 2. Add Standard Edges
    builder.add_edge(START, "classify_node")
    builder.add_edge("classify_node", "decision_engine_node")

    # 3. Add Conditional Routing (Decision Engine -> SOP3 or Out)
    builder.add_conditional_edges(
        "decision_engine_node",
        route_after_decision,
        {
            "process_sop3_node": "process_sop3_node",
            "out_node": "out_node"
        }
    )

    # 4. Continue SOP3 Flow
    builder.add_edge("process_sop3_node", "check_trigger_node")

    # 5. Add Conditional Routing (Check Trigger -> Flow A or Flow B)
    builder.add_conditional_edges(
        "check_trigger_node",
        route_flow,
        {
            "flow_a_node": "flow_a_node",
            "flow_b_node": "flow_b_node"
        }
    )

    # 6. Terminal Edges (Point terminal nodes to END)
    builder.add_edge("flow_a_node", END)
    builder.add_edge("flow_b_node", END)
    builder.add_edge("out_node", END)

    # Compile the graph
    return builder.compile()
