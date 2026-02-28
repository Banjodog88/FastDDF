# PDF extractor
import logging

logger = logging.getLogger(__name__)


def extract_lines(file_path: str) -> list[str]:
    """Extract text from a PDF file and return lines."""
    import pdfplumber

    lines: list[str] = []

    try:
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                try:
                    text = page.extract_text()
                    if text:
                        lines.extend(text.splitlines())
                except Exception as e:
                    logger.warning("Error extracting page from %s: %s", file_path, e)
    except Exception as e:
        raise ValueError(f"Cannot read PDF {file_path}: {e}") from e

    return lines
