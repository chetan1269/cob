def determine_sop(summary: str, body: str, classification: str) -> str:
    """
    Decision Engine (Strict Rule-Based logic)
    
    Rules:
    - If summary/body contains "2394" → SOP1
    - If contains "provider update" → SOP2
    - If classification == Appeal → SOP3
    - Else → Out of scope
    """
    # Combine body and summary for keyword search
    content = f"{summary} {body}".lower()
    
    if "2394" in content:
        return "SOP1"
    elif "provider update" in content:
        return "SOP2"
    elif classification == "Appeal":
        return "SOP3"
    else:
        return "Out of scope"
