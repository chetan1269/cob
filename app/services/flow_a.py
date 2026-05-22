from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from app.llm.client import extract_case_fields
from app.services.flow_a_step_5b import execute_step_5b
from app.services.paths import (
    ATTACHMENTS_DIR,
    CLAIM_DATA_CSV,
    ENROLLMENT_CSV,
    RESOLUTION_CSV,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

COB_EDIT_CODE = "CBI"
ERR_NOT_COB = "Discontinue: Claim denial is not a COB denial"
ERR_DOS_MISMATCH = "Display error: Date of service on case not matching FACETS"
ERR_MISSING_ENROLLMENT = "Flag missing enrollment context; route to human supervisor"
ERR_MISSING_DOCUMENT = "Display error: Appropriate Document not received from the Provider"

DOCUMENT_SIGNATURES = [
    ("primary payor eop", "Primary Payor EOP"),
    ("termination validation", "Termination Validation Letter"),
    ("medicaid screenshot", "Medicaid Screenshot"),
]


@dataclass
class FlowAResult:
    success: bool
    final_result: str
    decision: Optional[str] = None
    error_message: Optional[str] = None
    claimid: Optional[str] = None
    startdate: Optional[str] = None
    enrollment_context: Optional[Dict[str, Any]] = None
    documents_verified: Optional[List[str]] = None
    document_extractions: Optional[List[Dict[str, Any]]] = None

    def to_state_update(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "final_result": self.final_result,
            "decision": self.decision,
            "error_message": self.error_message,
            "claimid": self.claimid,
            "startdate": self.startdate,
            "enrollment_context": self.enrollment_context,
            "documents_verified": self.documents_verified,
            "document_extractions": self.document_extractions,
        }
        return {k: v for k, v in payload.items() if v is not None}


def _load_claims() -> pd.DataFrame:
    return pd.read_csv(CLAIM_DATA_CSV, dtype=str).apply(lambda col: col.str.strip() if col.dtype == object else col)


def _load_enrollment() -> pd.DataFrame:
    return pd.read_csv(ENROLLMENT_CSV, dtype=str).apply(lambda col: col.str.strip() if col.dtype == object else col)


def _parse_date(value: str) -> datetime:
    return datetime.strptime(str(value).strip()[:10], "%Y-%m-%d")


def _normalize_edit_code(value: str) -> str:
    return str(value).strip().upper()


def _get_claim_row(claims: pd.DataFrame, claimid: str) -> Optional[pd.Series]:
    matches = claims[claims["claimid"] == str(claimid)]
    if matches.empty:
        return None
    return matches.iloc[0]


def _get_enrollment_for_claim(enrollment: pd.DataFrame, enrollid: str) -> Optional[Dict[str, str]]:
    matches = enrollment[enrollment["enrollid"] == str(enrollid)]
    if matches.empty:
        return None
    row = matches.iloc[0]
    return {
        "enrollid": row["enrollid"],
        "memid": row["memid"],
        "effdate": row["effdate"],
        "termdate": row["termdate"],
        "segtype": row["segtype"],
    }


def _get_ext_segment(enrollment: pd.DataFrame, memid: str, enrollid: str) -> Optional[Dict[str, str]]:
    linked = _get_enrollment_for_claim(enrollment, enrollid)
    if linked and linked["segtype"].upper() == "EXT":
        return linked
    ext_rows = enrollment[
        (enrollment["memid"] == str(memid)) & (enrollment["segtype"].str.upper() == "EXT")
    ]
    if ext_rows.empty:
        return None
    row = ext_rows.iloc[0]
    return {
        "enrollid": row["enrollid"],
        "memid": row["memid"],
        "effdate": row["effdate"],
        "termdate": row["termdate"],
        "segtype": row["segtype"],
    }


def _pdf_text(path: Path) -> str:
    try:
        import pdfplumber
    except ImportError:
        logger.warning("pdfplumber not installed; using filename-only document check")
        return ""

    try:
        with pdfplumber.open(path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages).lower()
    except Exception as exc:
        logger.warning("Could not read PDF %s: %s", path, exc)
        return ""


def _filename_matches_document(name: str) -> Optional[str]:
    lowered = name.lower()
    for needle, label in DOCUMENT_SIGNATURES:
        if needle.replace(" ", "") in lowered.replace(" ", "").replace("_", ""):
            return label
        if needle in lowered:
            return label
    return None


def _verify_provider_documents(claimid: str) -> tuple[bool, List[str]]:
    claim_dir = ATTACHMENTS_DIR / str(claimid)
    if not claim_dir.is_dir():
        return False, []

    verified: List[str] = []
    for path in claim_dir.iterdir():
        if not path.is_file():
            continue

        label = _filename_matches_document(path.name)
        if label and label not in verified:
            verified.append(label)

        if path.suffix.lower() == ".pdf":
            text = _pdf_text(path)
            for needle, doc_label in DOCUMENT_SIGNATURES:
                if needle in text and doc_label not in verified:
                    verified.append(doc_label)

    return len(verified) > 0, verified


def _log_resolution(
    *,
    claimid: str,
    memid: str,
    enrollid: str,
    case_startdate: str,
    enrollment: Optional[Dict[str, str]],
    decision: Optional[str],
    error_message: Optional[str],
    documents_verified: Optional[List[str]],
) -> None:
    row = {
        "timestamp": datetime.utcnow().isoformat(timespec="seconds"),
        "claimid": claimid,
        "memid": memid,
        "enrollid": enrollid,
        "case_startdate": case_startdate,
        "effdate": enrollment.get("effdate") if enrollment else "",
        "termdate": enrollment.get("termdate") if enrollment else "",
        "segtype": enrollment.get("segtype") if enrollment else "",
        "decision": decision or "",
        "error_message": error_message or "",
        "documents_verified": "|".join(documents_verified or []),
    }
    df = pd.DataFrame([row])
    header = not RESOLUTION_CSV.exists() or RESOLUTION_CSV.stat().st_size == 0
    df.to_csv(RESOLUTION_CSV, mode="a", header=header, index=False)
    logger.info("Logged resolution for claim %s: %s", claimid, decision or error_message)


def execute_flow_a(
    subject: str,
    body: str,
    claimid: Optional[str] = None,
    startdate: Optional[str] = None,
) -> FlowAResult:
    """
    Flow A: System of Record Verification (steps 1–5).
    """
    resolved_claimid, resolved_startdate = extract_case_fields(
        subject, body, claimid=claimid, startdate=startdate
    )

    if not resolved_claimid or not resolved_startdate:
        return FlowAResult(
            success=False,
            final_result="Discontinue: Missing claimid or startdate on case",
            error_message="Missing claimid or startdate on case",
            claimid=resolved_claimid,
            startdate=resolved_startdate,
        )

    claims = _load_claims()
    enrollment_df = _load_enrollment()
    claim_row = _get_claim_row(claims, resolved_claimid)

    if claim_row is None:
        return FlowAResult(
            success=False,
            final_result=ERR_NOT_COB,
            error_message=ERR_NOT_COB,
            claimid=resolved_claimid,
            startdate=resolved_startdate,
        )

    # Step 1: COB denial check (Edit Code == CBI)
    edit_code = _normalize_edit_code(claim_row.get("Edit Code", ""))
    if edit_code != COB_EDIT_CODE:
        _log_resolution(
            claimid=resolved_claimid,
            memid=str(claim_row.get("memid", "")),
            enrollid=str(claim_row.get("enrollid", "")),
            case_startdate=resolved_startdate,
            enrollment=None,
            decision=None,
            error_message=ERR_NOT_COB,
            documents_verified=None,
        )
        return FlowAResult(
            success=False,
            final_result=ERR_NOT_COB,
            error_message=ERR_NOT_COB,
            claimid=resolved_claimid,
            startdate=resolved_startdate,
        )

    memid = str(claim_row["memid"])
    enrollid = str(claim_row["enrollid"])
    facets_startdate = str(claim_row["startdate"])

    # Step 2: DOS match
    if resolved_startdate != facets_startdate:
        _log_resolution(
            claimid=resolved_claimid,
            memid=memid,
            enrollid=enrollid,
            case_startdate=resolved_startdate,
            enrollment=None,
            decision=None,
            error_message=ERR_DOS_MISMATCH,
            documents_verified=None,
        )
        return FlowAResult(
            success=False,
            final_result=ERR_DOS_MISMATCH,
            error_message=ERR_DOS_MISMATCH,
            claimid=resolved_claimid,
            startdate=resolved_startdate,
        )

    # Step 3: Enrollment context
    enrollment_ctx = _get_enrollment_for_claim(enrollment_df, enrollid)
    if not enrollment_ctx:
        _log_resolution(
            claimid=resolved_claimid,
            memid=memid,
            enrollid=enrollid,
            case_startdate=resolved_startdate,
            enrollment=None,
            decision="SUPERVISOR_REVIEW",
            error_message=ERR_MISSING_ENROLLMENT,
            documents_verified=None,
        )
        return FlowAResult(
            success=False,
            final_result=ERR_MISSING_ENROLLMENT,
            error_message=ERR_MISSING_ENROLLMENT,
            decision="SUPERVISOR_REVIEW",
            claimid=resolved_claimid,
            startdate=resolved_startdate,
        )

    # Step 4: Provider documents
    docs_ok, verified_docs = _verify_provider_documents(resolved_claimid)
    if not docs_ok:
        _log_resolution(
            claimid=resolved_claimid,
            memid=memid,
            enrollid=enrollid,
            case_startdate=resolved_startdate,
            enrollment=enrollment_ctx,
            decision=None,
            error_message=ERR_MISSING_DOCUMENT,
            documents_verified=verified_docs,
        )
        return FlowAResult(
            success=False,
            final_result=ERR_MISSING_DOCUMENT,
            error_message=ERR_MISSING_DOCUMENT,
            claimid=resolved_claimid,
            startdate=resolved_startdate,
            enrollment_context=enrollment_ctx,
            documents_verified=verified_docs,
        )

    # Step 5: EXT timeline intersection
    ext_segment = _get_ext_segment(enrollment_df, memid, enrollid)
    if not ext_segment:
        _log_resolution(
            claimid=resolved_claimid,
            memid=memid,
            enrollid=enrollid,
            case_startdate=resolved_startdate,
            enrollment=enrollment_ctx,
            decision="SUPERVISOR_REVIEW",
            error_message="No EXT enrollment segment found",
            documents_verified=verified_docs,
        )
        return FlowAResult(
            success=False,
            final_result="No EXT enrollment segment found; route to human supervisor",
            error_message="No EXT enrollment segment found",
            decision="SUPERVISOR_REVIEW",
            claimid=resolved_claimid,
            startdate=resolved_startdate,
            enrollment_context=enrollment_ctx,
            documents_verified=verified_docs,
        )

    case_date = _parse_date(resolved_startdate)
    term_date = _parse_date(ext_segment["termdate"])

    if term_date < case_date:
        decision = "Appeal Overturned"
        rationale = (
            f"FACETS external enrollment segment termed with end date {ext_segment['termdate']} "
            f"before claim date of service {resolved_startdate}. "
            f"Claim {resolved_claimid} incorrectly denied due to COB; appeal overturned."
        )
        final_result = f"{decision}: {rationale}"
        extraction_summary = None
    else:
        decision, final_result, docs_5b, extraction_summary = execute_step_5b(
            claimid=resolved_claimid,
            date_of_service=resolved_startdate,
            ext_segment=ext_segment,
        )
        verified_docs = list(dict.fromkeys(verified_docs + docs_5b))

    _log_resolution(
        claimid=resolved_claimid,
        memid=memid,
        enrollid=enrollid,
        case_startdate=resolved_startdate,
        enrollment=ext_segment,
        decision=decision,
        error_message=None,
        documents_verified=verified_docs,
    )

    return FlowAResult(
        success=True,
        final_result=final_result,
        decision=decision,
        claimid=resolved_claimid,
        startdate=resolved_startdate,
        enrollment_context=ext_segment,
        documents_verified=verified_docs,
        document_extractions=extraction_summary,
    )
