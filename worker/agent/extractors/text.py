# Plain text reader
import logging

import chardet

logger = logging.getLogger(__name__)


def extract_lines(file_path: str) -> list[str]:
    """Read a plain text file and return its lines.

    Tries UTF-8 first, then falls back to chardet encoding detection.
    """
    # Try UTF-8 first (most common)
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read().splitlines()
    except UnicodeDecodeError:
        pass

    # Fall back to chardet
    with open(file_path, "rb") as f:
        raw = f.read()

    detected = chardet.detect(raw)
    encoding = detected.get("encoding") or "utf-8"
    logger.debug("Detected encoding %s for %s", encoding, file_path)

    return raw.decode(encoding, errors="replace").splitlines()
