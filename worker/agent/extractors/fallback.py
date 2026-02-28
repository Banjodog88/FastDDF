# Binary detection & fallback
import logging

import chardet

logger = logging.getLogger(__name__)

# If chardet confidence is below this, treat as binary
MIN_CONFIDENCE = 0.5


def extract_lines(file_path: str) -> list[str]:
    """Try to extract text from an unknown file type.

    Tries UTF-8, then chardet detection. Raises if the file appears binary.
    """
    with open(file_path, "rb") as f:
        raw = f.read()

    if not raw:
        return []

    # Quick binary check: look for null bytes in the first 8KB
    sample = raw[:8192]
    if b"\x00" in sample:
        raise ValueError(f"Binary file, skipping: {file_path}")

    # Try UTF-8 first
    try:
        return raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        pass

    # Fall back to chardet
    detected = chardet.detect(raw)
    encoding = detected.get("encoding")
    confidence = detected.get("confidence", 0)

    if not encoding or confidence < MIN_CONFIDENCE:
        raise ValueError(
            f"Cannot determine encoding (confidence={confidence:.2f}): {file_path}"
        )

    logger.debug("Fallback decoded %s with %s (%.0f%%)", file_path, encoding, confidence * 100)
    return raw.decode(encoding, errors="replace").splitlines()
