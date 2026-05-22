"""Extract text from provider attachments for Flow A step 5b."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import List, Optional

from app.utils.logger import get_logger

logger = get_logger(__name__)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".bmp"}
PDF_EXTENSIONS = {".pdf"}


class DocumentKind(str, Enum):
    MEDICAID_SCREENSHOT = "medicaid_screenshot"
    PRIMARY_PAYOR_EOP = "primary_payor_eop"
    TERMINATION_VALIDATION = "termination_validation"
    UNKNOWN = "unknown"


@dataclass
class ExtractedDocument:
    path: Path
    kind: DocumentKind
    text: str
    extraction_method: str


def classify_document(path: Path) -> DocumentKind:
    name = path.name.lower()
    if path.suffix.lower() in IMAGE_EXTENSIONS:
        return DocumentKind.MEDICAID_SCREENSHOT
    if any(k in name for k in ("medicaid", "ahcccs", "eligibility", "screenshot")):
        return DocumentKind.MEDICAID_SCREENSHOT
    if any(k in name for k in ("eop", "explanation", "payment", "primary payor", "primary_payor")):
        return DocumentKind.PRIMARY_PAYOR_EOP
    if "termination" in name:
        return DocumentKind.TERMINATION_VALIDATION
    if path.suffix.lower() in PDF_EXTENSIONS:
        return DocumentKind.PRIMARY_PAYOR_EOP
    return DocumentKind.UNKNOWN


def _extract_with_ocr(path: Path) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        logger.warning("OCR dependencies missing (%s); returning empty text", exc)
        return ""

    try:
        image = Image.open(path)
        text = pytesseract.image_to_string(image)
        return (text or "").strip()
    except Exception as exc:
        logger.warning("OCR failed for %s: %s", path, exc)
        return ""


def _extract_with_pymupdf4llm(path: Path) -> str:
    try:
        import pymupdf4llm
    except ImportError as exc:
        logger.warning("pymupdf4llm not installed (%s); returning empty text", exc)
        return ""

    try:
        markdown = pymupdf4llm.to_markdown(str(path))
        return (markdown or "").strip()
    except Exception as exc:
        logger.warning("pymupdf4llm extraction failed for %s: %s", path, exc)
        return ""


def extract_document_text(path: Path, kind: DocumentKind) -> tuple[str, str]:
    """
    Medicaid snapshots -> OCR.
    EOP / termination / other PDFs -> pymupdf4llm markdown extraction.
    """
    if kind == DocumentKind.MEDICAID_SCREENSHOT or path.suffix.lower() in IMAGE_EXTENSIONS:
        return _extract_with_ocr(path), "ocr"
    if path.suffix.lower() in PDF_EXTENSIONS:
        return _extract_with_pymupdf4llm(path), "pymupdf4llm"
    return "", "none"


def load_claim_attachments(claim_dir: Path) -> List[ExtractedDocument]:
    if not claim_dir.is_dir():
        return []

    documents: List[ExtractedDocument] = []
    for path in sorted(claim_dir.iterdir()):
        if not path.is_file():
            continue

        kind = classify_document(path)
        text, method = extract_document_text(path, kind)
        documents.append(
            ExtractedDocument(
                path=path,
                kind=kind,
                text=text,
                extraction_method=method,
            )
        )
        logger.info(
            "Extracted %s via %s (%d chars) — %s",
            kind.value,
            method,
            len(text),
            path.name,
        )

    return documents
