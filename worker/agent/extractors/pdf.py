# PDF extractor
import logging

import pdfplumber

logger = logging.getLogger(__name__)


def extract_lines(file_path: str) -> list[str]:
    """Extract text from a PDF file and return lines."""
    lines: list[str] = []

    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                lines.extend(text.splitlines())

    return lines
