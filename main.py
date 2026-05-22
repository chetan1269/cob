from integrations.email.reader import get_outlook_email
from app.utils.logger import get_logger
from app.graph.builder import build_graph

logger = get_logger("main")

def main():
    logger.info("Initializing and compiling LangGraph agent...")
    graph = build_graph()
    
    logger.info("Checking Outlook inbox...")
    email = get_outlook_email()
    
    if not email:
        logger.info("No email to process. Exiting.")
        return
        
    
    logger.info(f"\n{'='*50}\nProcessing Email\n{'='*50}")
    logger.info(f"Subject: {email['subject']}")
    logger.info(f"Sender:  {email['sender']}")
    
    # 1. Define Initial State
    initial_state = {
        "subject": email["subject"],
        "body": email["body"],
        "sender": email["sender"]
    }
    
    # 2. Invoke Graph
    try:
        final_state = graph.invoke(initial_state)
        
        # 3. Output Results
        logger.info(f"\n[RESULTS]")
        logger.info(f"Classification : {final_state.get('classification')}")
        logger.info(f"SOP Assigned   : {final_state.get('sop')}")
        if final_state.get("trigger_source"):
            logger.info(f"Trigger Source : {final_state.get('trigger_source')}")
        if final_state.get("claimid"):
            logger.info(f"Claim ID       : {final_state.get('claimid')}")
        if final_state.get("decision"):
            logger.info(f"Decision       : {final_state.get('decision')}")
        if final_state.get("error_message"):
            logger.info(f"Error          : {final_state.get('error_message')}")
        if final_state.get("document_extractions"):
            logger.info(f"Doc extractions: {final_state.get('document_extractions')}")
        logger.info(f"Final Outcome  : {final_state.get('final_result')}\n")
        
    except Exception as e:
        logger.error(f"Error processing email: {e}")

if __name__ == "__main__":
    main()
