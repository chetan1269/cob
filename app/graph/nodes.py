from app.graph.state import AgentState
from app.llm.client import dummy_llm_classify
from app.services.sop_router import determine_sop
from app.services.flow_a import execute_flow_a
from app.utils.logger import get_logger

logger = get_logger(__name__)

def classify_node(state: AgentState) -> dict:
    """Uses LLM to generate classification and summary."""
    logger.info("Executing classify_node...")
    llm_result = dummy_llm_classify(state["subject"], state["body"])
    logger.info(f"LLM Classification: {llm_result['classification']}")
    return {
        "classification": llm_result["classification"],
        "summary": llm_result["summary"]
    }

def decision_engine_node(state: AgentState) -> dict:
    """Strict rule-based logic to determine SOP."""
    logger.info("Executing decision_engine_node...")
    sop = determine_sop(
        summary=state.get("summary", ""),
        body=state["body"],
        classification=state.get("classification", "")
    )
    logger.info(f"Decision Engine determined SOP: {sop}")
    return {"sop": sop}

def process_sop3_node(state: AgentState) -> dict:
    """Entry node for SOP3 processing."""
    logger.info("Executing process_sop3_node...")
    return {}

def check_trigger_node(state: AgentState) -> dict:
    """Detects trigger source for SOP3 flow."""
    logger.info("Executing check_trigger_node...")
    sender = state.get("sender", "").lower()
    
    if "cobcoverageupdate" in sender:
        trigger_source = "COB"
    else:
        trigger_source = "PROVIDER"
        
    logger.info(f"Trigger source identified as: {trigger_source}")
    return {"trigger_source": trigger_source}

def flow_a_node(state: AgentState) -> dict:
    """Flow A: System of Record Verification (steps 1–5)."""
    logger.info("Executing flow_a_node (System of Record Verification)...")
    result = execute_flow_a(
        subject=state["subject"],
        body=state["body"],
        claimid=state.get("claimid"),
        startdate=state.get("startdate"),
    )
    logger.info("Flow A outcome: %s", result.final_result)
    if result.error_message:
        logger.info("Flow A error: %s", result.error_message)
    if result.decision:
        logger.info("Flow A decision: %s", result.decision)
    return result.to_state_update()

def flow_b_node(state: AgentState) -> dict:
    """Terminal node for COB flow."""
    logger.info("Executing flow_b_node...")
    return {"final_result": "Processed via COB Flow"}

def out_node(state: AgentState) -> dict:
    """Terminal node for out of scope or unhandled SOPs."""
    logger.info("Executing out_node...")
    return {"final_result": "Not in our scope"}
