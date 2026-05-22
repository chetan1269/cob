from app.graph.state import AgentState

def route_after_decision(state: AgentState) -> str:
    """
    Evaluates state after decision engine.
    Returns the name of the next node.
    """
    sop = state.get("sop")
    if sop == "SOP3":
        return "process_sop3_node"
    # SOP1, SOP2, or Out of scope goes to out_node per the architecture diagram
    return "out_node"

def route_flow(state: AgentState) -> str:
    """
    Evaluates trigger source in SOP3 flow.
    Returns the name of the next node.
    """
    trigger_source = state.get("trigger_source")
    if trigger_source == "COB":
        return "flow_b_node"
    return "flow_a_node"
