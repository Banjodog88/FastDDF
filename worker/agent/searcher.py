# File search logic
import asyncio
import logging
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from agent.extractors import fallback, office, pdf, text

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=8)

# MIME type detection — try python-magic, fall back to extension-based.
# python-magic requires libmagic, which may segfault on import on Windows
# if the native DLL is missing. Guard with a subprocess probe.
_use_magic = False


def _probe_magic() -> bool:
    """Check if python-magic is usable without risking a segfault."""
    import subprocess
    try:
        result = subprocess.run(
            [sys.executable, "-c", "import magic; magic.from_buffer(b'x', mime=True)"],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except Exception:
        return False


if _probe_magic():
    try:
        import magic
        _use_magic = True
    except Exception:
        pass

if not _use_magic:
    logger.info("python-magic not available, using extension-based detection")


def _detect_mime(file_path: str) -> str:
    if _use_magic:
        try:
            return magic.from_file(file_path, mime=True)
        except Exception:
            return _mime_from_extension(file_path)
    return _mime_from_extension(file_path)


# Extension → category mapping
_TEXT_EXTENSIONS = {
    ".txt", ".log", ".md", ".csv", ".json", ".xml", ".html", ".htm",
    ".css", ".js", ".ts", ".jsx", ".tsx", ".py", ".java", ".c", ".cpp",
    ".h", ".hpp", ".cs", ".go", ".rs", ".rb", ".php", ".sh", ".bash",
    ".zsh", ".bat", ".ps1", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".conf", ".env", ".sql", ".r", ".m", ".swift", ".kt", ".scala",
    ".pl", ".lua", ".vim", ".el", ".clj", ".hs", ".erl", ".ex",
    ".exs", ".vue", ".svelte", ".astro", ".tf", ".hcl", ".rst",
    ".tex", ".bib", ".makefile", ".dockerfile", ".gitignore",
}


def _mime_from_extension(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return "application/pdf"
    if ext == ".docx":
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if ext == ".xlsx":
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if ext in _TEXT_EXTENSIONS:
        return "text/plain"
    return "application/octet-stream"


def _get_extractor(mime: str, file_path: str):
    """Return the appropriate extract_lines function for a MIME type."""
    ext = os.path.splitext(file_path)[1].lower()

    if mime == "application/pdf" or ext == ".pdf":
        return pdf.extract_lines
    if ext == ".docx" or "wordprocessingml" in mime:
        return office.extract_lines
    if ext == ".xlsx" or "spreadsheetml" in mime:
        return office.extract_lines
    if mime.startswith("text/") or ext in _TEXT_EXTENSIONS:
        return text.extract_lines

    return fallback.extract_lines


def _extract_lines_sync(file_path: str) -> list[str]:
    """Detect file type and extract lines using the appropriate extractor."""
    mime = _detect_mime(file_path)
    extractor = _get_extractor(mime, file_path)
    return extractor(file_path)


def _build_matcher(query: str, mode: str, case_sensitive: bool):
    """Build a match function based on mode and case sensitivity."""
    if mode == "regex":
        flags = 0 if case_sensitive else re.IGNORECASE
        try:
            pattern = re.compile(query, flags)
        except re.error as e:
            raise ValueError(f"Invalid regex pattern {query!r}: {e}") from e
        return pattern.search
    else:
        # Exact (substring) matching
        if case_sensitive:
            return lambda line: query in line
        else:
            query_lower = query.lower()
            return lambda line: query_lower in line.lower()


CONTEXT_SIZE = 2


async def search_file(
    file_path: str, query: str, mode: str, case_sensitive: bool
):
    """Search a single file for matches. Yields dicts with keys:
    line_number, match_text, context_before, context_after.

    Extraction runs in a thread pool to avoid blocking the event loop.
    """
    loop = asyncio.get_event_loop()
    lines = await loop.run_in_executor(_executor, _extract_lines_sync, file_path)

    matcher = _build_matcher(query, mode, case_sensitive)

    for i, line in enumerate(lines):
        if matcher(line):
            yield {
                "line_number": i + 1,
                "match_text": line,
                "context_before": lines[max(0, i - CONTEXT_SIZE) : i],
                "context_after": lines[i + 1 : i + 1 + CONTEXT_SIZE],
            }
