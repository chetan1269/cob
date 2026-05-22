"""SOP Flow A step 5b — active EXT segment further investigation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from app.llm.client import llm_evaluate_step_5b
from app.services.document_extractor import (
    DocumentKind,
    ExtractedDocument,
    load_claim_attachments,
)
from app.services.paths import ATTACHMENTS_DIR
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _documents_for_llm(extracted: List[ExtractedDocument]) -> List[Dict[str, str]]:
    payloads = []
    for doc in extracted:
        payloads.append(
            {
                "filename": doc.path.name,
                "kind": doc.kind.value,
                "extraction_method": doc.extraction_method,
                "text": doc.text,
            }
        )
    return payloads


def execute_step_5b(
    *,
    claimid: str,
    date_of_service: str,
    ext_segment: Dict[str, str],
) -> Tuple[str, str, List[str], List[Dict[str, Any]]]:
    """
    Run step 5b document extraction (OCR / pymupdf4llm) and LLM adjudication.

    Returns: (decision, final_result, documents_verified, extraction_summary)
    """
    claim_dir = ATTACHMENTS_DIR / str(claimid)
    extracted = load_claim_attachments(claim_dir)

    extraction_summary = [
        {
            "file": d.path.name,
            "kind": d.kind.value,
            "method": d.extraction_method,
            "chars": len(d.text),
        }
        for d in extracted
    ]

    documents_verified = list(
        {
            {
                DocumentKind.MEDICAID_SCREENSHOT: "Medicaid Screenshot",
                DocumentKind.PRIMARY_PAYOR_EOP: "Primary Payor EOP",
                DocumentKind.TERMINATION_VALIDATION: "Termination Validation Letter",
                DocumentKind.UNKNOWN: "Provider Document",
            }[d.kind]
            for d in extracted
        }
    )

    if not extracted:
        decision = "COB Verification Email Required"
        final_result = (
            f"{decision}: No attachments available for step 5b analysis. "
            "Send COB verification email per SOP template."
        )
        return decision, final_result, documents_verified, extraction_summary

    llm_result = llm_evaluate_step_5b(
        claimid=claimid,
        date_of_service=date_of_service,
        ext_termdate=ext_segment["termdate"],
        ext_effdate=ext_segment["effdate"],
        documents=_documents_for_llm(extracted),
    )

    if llm_result.get("_error"):
        logger.warning("Step 5b LLM error: %s", llm_result["_error"])

    outcome = str(llm_result.get("outcome", "COB Verification Email Required"))
    rationale = str(llm_result.get("rationale", ""))

    # Normalize outcome labels to SOP vocabulary
    if "upheld" in outcome.lower():
        decision = "Appeal Upheld"
    elif "overturned" in outcome.lower():
        decision = "Appeal Overturned"
    elif "verification" in outcome.lower() or "email" in outcome.lower():
        decision = "COB Verification Email Required"
    else:
        decision = outcome

    final_result = f"{decision}: {rationale}"
    logger.info("Step 5b decision for claim %s: %s", claimid, decision)

    return decision, final_result, documents_verified, extraction_summary
