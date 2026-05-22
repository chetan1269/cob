from typing import Dict, Optional
from msal import PublicClientApplication
import requests
from app.utils.logger import get_logger

logger = get_logger(__name__)

CLIENT_ID = "fd4d8e5f-fb69-4224-b0d3-fa659253b542"
AUTHORITY = "https://login.microsoftonline.com/common"
SCOPES = ["Mail.Read"]

def get_outlook_email() -> Optional[Dict[str, str]]:
    """
    Connects to Outlook via Microsoft Graph API using interactive auth.
    Returns the most recent email.
    """
    app = PublicClientApplication(CLIENT_ID, authority=AUTHORITY)
    
    logger.info("Acquiring token interactively (please check your browser)...")
    result = app.acquire_token_interactive(scopes=SCOPES)
    
    if "access_token" not in result:
        logger.error(f"Failed to acquire token: {result.get('error')}")
        return None
        
    access_token = result["access_token"]
    headers = {
        "Authorization": f"Bearer {access_token}"
    }
    
    # Fetch the 1 most recent email using Microsoft Graph
    url = "https://graph.microsoft.com/v1.0/me/messages?$top=1&$orderby=receivedDateTime desc"
    
    logger.info("Fetching the latest email from Microsoft Graph API...")
    response = requests.get(url, headers=headers)
    
    if response.status_code != 200:
        logger.error(f"Graph API Error: {response.status_code} - {response.text}")
        return None
        
    data = response.json()
    messages = data.get("value", [])
    
    if not messages:
        logger.info("No emails found in inbox.")
        return None
        
    msg = messages[0]
    
    # Extract subject
    subject = msg.get("subject", "No Subject")
    
    # Extract body content (fallback to bodyPreview if content is missing)
    body = ""
    if "body" in msg and "content" in msg["body"]:
        body = msg["body"]["content"]
    else:
        body = msg.get("bodyPreview", "")
        
    # Extract sender
    sender = ""
    if "sender" in msg and "emailAddress" in msg["sender"]:
        sender = msg["sender"]["emailAddress"].get("address", "")
    elif "from" in msg and "emailAddress" in msg["from"]:
        sender = msg["from"]["emailAddress"].get("address", "")
        
    return {
        "subject": subject,
        "body": body,
        "sender": sender
    }
