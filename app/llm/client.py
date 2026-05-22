import re
from typing import Dict, Optional, Tuple

from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv

load_dotenv()

class CaseFields(BaseModel):
    """Structured case fields extracted from email or appeal correspondence."""
    claimid: Optional[str] = Field(
        default=None,
        description="Claim number or claim ID. Digits only, no prefixes.",
    )
    startdate: Optional[str] = Field(
        default=None,
        description="Date of service (DOS) in YYYY-MM-DD format.",
    )
    member_id: Optional[str] = Field(
        default=None,
        description="Member ID if mentioned in the text.",
    )
    member_name: Optional[str] = Field(
        default=None,
        description="Member full name if mentioned.",
    )
    date_of_birth: Optional[str] = Field(
        default=None,
        description="Member date of birth in YYYY-MM-DD if mentioned.",
    )


class Step5bDecision(BaseModel):
    """SOP Flow A step 5b outcome after document + coverage analysis."""
    outcome: str = Field(
        description=(
            "One of: 'Appeal Upheld', 'Appeal Overturned', "
            "'COB Verification Email Required'"
        ),
    )
    rationale: str = Field(
        description="Full rationale using actual dates, claim id, and plan names from documents.",
    )
    active_other_carrier_on_dos: Optional[bool] = Field(
        default=None,
        description="True if member has active non-Healwell coverage on DOS.",
    )
    plan_name: Optional[str] = Field(
        default=None,
        description="Other carrier or plan name if identified.",
    )
    cob_section_found: Optional[bool] = Field(
        default=None,
        description="Whether Primary Payor doc has COB/Other Insurance section.",
    )
    documents_used: list[str] = Field(
        default_factory=list,
        description="Filenames that informed the decision.",
    )


class EmailClassification(BaseModel):
    classification: str = Field(description="The classification of the email. Output 'Appeal' if it's an appeal, otherwise 'Other'.")
    summary: str = Field(description="A brief summary of the email content.")

def dummy_llm_classify(subject: str, body: str) -> Dict[str, str]:
    """
    Uses an LLM (OpenAI) to classify and summarize an email.
    Ensure OPENAI_API_KEY is set in your environment or .env file.
    """
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    structured_llm = llm.with_structured_output(EmailClassification)
    
    prompt = f"Analyze the following email.\n\nSubject: {subject}\n\nBody: {body}\n\nPlease classify it and provide a brief summary."
    
    try:
        result = structured_llm.invoke(prompt)
        return {
            "classification": result.classification,
            "summary": result.summary
        }
    except Exception as e:
        # Fallback in case of API failure or missing key
        return {
            "classification": "Other",
            "summary": f"Error calling LLM: {str(e)}"
        }


def _normalize_claimid(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    digits = re.sub(r"\D", "", str(value).strip())
    return digits or None


def _normalize_startdate(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    text = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    slash_match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if slash_match:
        month, day, year = slash_match.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}"
    return None


def extract_case_fields(
    subject: str,
    body: str,
    claimid: Optional[str] = None,
    startdate: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract claimid and date of service from unstructured email text using LLM only.
    Explicit claimid/startdate overrides are normalized and take precedence when provided.
    Ensure OPENAI_API_KEY is set in your environment or .env file.
    """
    if claimid and startdate:
        return _normalize_claimid(claimid), _normalize_startdate(startdate)

    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    structured_llm = llm.with_structured_output(CaseFields)

    prompt = (
        "Extract case fields from this healthcare COB appeal email. "
        "The email may be unstructured, forwarded, or use varied wording.\n"
        "Rules:\n"
        "- claimid: numeric claim identifier only (e.g. from 'Claim #', 'Claim -', 're: 1001')\n"
        "- startdate: date of service (DOS) as YYYY-MM-DD; convert any date format found\n"
        "- member_id, member_name, date_of_birth: extract if clearly stated\n"
        "- Use null for any field not clearly present; do not guess or invent values\n\n"
        f"Subject: {subject}\n\nBody:\n{body}"
    )

    try:
        result = structured_llm.invoke(prompt)
        resolved_claimid = _normalize_claimid(claimid) or _normalize_claimid(result.claimid)
        resolved_startdate = _normalize_startdate(startdate) or _normalize_startdate(
            result.startdate
        )
        return resolved_claimid, resolved_startdate
    except Exception:
        return _normalize_claimid(claimid), _normalize_startdate(startdate)


def llm_evaluate_step_5b(
    *,
    claimid: str,
    date_of_service: str,
    ext_termdate: str,
    ext_effdate: str,
    documents: list[dict],
) -> Dict[str, object]:
    """
    Evaluate SOP Flow A step 5b using extracted attachment text.
    documents: list of {filename, kind, extraction_method, text}
    """
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    structured_llm = llm.with_structured_output(Step5bDecision)

    doc_blocks = []
    for doc in documents:
        preview = (doc.get("text") or "")[:12000]
        doc_blocks.append(
            f"---\nFile: {doc.get('filename')}\n"
            f"Type: {doc.get('kind')}\n"
            f"Extracted via: {doc.get('extraction_method')}\n"
            f"Content:\n{preview}\n"
        )

    prompt = (
        "You are a CareSource COB appeals analyst executing SOP Flow A Step 5b.\n"
        "External enrollment is ACTIVE on the date of service (termination/end date >= DOS).\n"
        "Use ONLY the extracted document text below. Do not invent coverage.\n\n"
        f"Claim ID: {claimid}\n"
        f"Date of Service (DOS): {date_of_service}\n"
        f"FACETS External segment effective date: {ext_effdate}\n"
        f"FACETS External segment termination/end date: {ext_termdate}\n\n"
        "Decision rules (in order):\n"
        "1. Medicaid Eligibility Screenshot (OCR): If AHCCCS shows active medical coverage "
        "from a carrier OTHER than Healwell with start <= DOS and end >= DOS -> Appeal Upheld.\n"
        "2. If no qualifying Medicaid coverage, check Primary Payor EOP / termination PDFs.\n"
        "3. If Primary Payor doc lacks COB/Other Insurance section -> COB Verification Email Required.\n"
        "4. If COB section exists and other plan coverage spans DOS (start < DOS < end) -> Appeal Upheld.\n"
        "5. If COB section exists but dates do NOT span DOS -> COB Verification Email Required.\n"
        "6. If documents are insufficient or ambiguous -> COB Verification Email Required.\n"
        "7. Appeal Overturned only if documents clearly prove NO other-carrier coverage on DOS.\n\n"
        "Rationale must include actual dates and plan names when present.\n\n"
        "EXTRACTED DOCUMENTS:\n" + "\n".join(doc_blocks or ["(no document text)"])
    )

    try:
        result = structured_llm.invoke(prompt)
        return {
            "outcome": result.outcome,
            "rationale": result.rationale,
            "active_other_carrier_on_dos": result.active_other_carrier_on_dos,
            "plan_name": result.plan_name,
            "cob_section_found": result.cob_section_found,
            "documents_used": result.documents_used,
        }
    except Exception as e:
        return {
            "outcome": "COB Verification Email Required",
            "rationale": f"LLM evaluation unavailable ({e}). Escalate to COB verification team.",
            "active_other_carrier_on_dos": None,
            "plan_name": None,
            "cob_section_found": None,
            "documents_used": [],
            "_error": str(e),
        }
