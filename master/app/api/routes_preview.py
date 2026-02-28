import logging
import os

import aiofiles
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/preview", tags=["preview"])
logger = logging.getLogger(__name__)

CONTEXT_LINES = 5  # 5 before + target + 5 after ≈ 10 lines centered
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


@router.get("")
async def preview_file(
    path: str = Query(..., description="Absolute path to the file"),
    line: int = Query(..., ge=1, description="Line number to center on"),
):
    # Resolve to canonical path
    resolved = os.path.realpath(path)

    if not os.path.isfile(resolved):
        raise HTTPException(status_code=404, detail="File not found")

    # Check file size before reading
    try:
        file_size = os.path.getsize(resolved)
    except OSError:
        raise HTTPException(status_code=403, detail="Cannot access file")

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({file_size} bytes, max {MAX_FILE_SIZE})",
        )

    try:
        async with aiofiles.open(resolved, mode="r", errors="replace") as f:
            all_lines = await f.readlines()
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Error reading file: {e}")

    total_lines = len(all_lines)
    start = max(0, line - 1 - CONTEXT_LINES)
    end = min(total_lines, line + CONTEXT_LINES)

    lines = [
        {"line_number": i + 1, "content": all_lines[i].rstrip("\n\r")}
        for i in range(start, end)
    ]

    return {
        "path": resolved,
        "total_lines": total_lines,
        "start_line": start + 1,
        "end_line": end,
        "lines": lines,
    }
