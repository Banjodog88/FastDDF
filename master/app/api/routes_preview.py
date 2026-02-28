import os

import aiofiles
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/preview", tags=["preview"])

CONTEXT_LINES = 5  # 5 before + target + 5 after ≈ 10 lines centered


@router.get("")
async def preview_file(
    path: str = Query(..., description="Absolute path to the file"),
    line: int = Query(..., ge=1, description="Line number to center on"),
):
    # Path traversal validation: resolve and reject relative components
    resolved = os.path.realpath(path)
    if ".." in os.path.relpath(resolved, os.path.dirname(resolved)):
        raise HTTPException(status_code=400, detail="Invalid path")

    if not os.path.isfile(resolved):
        raise HTTPException(status_code=404, detail="File not found")

    try:
        async with aiofiles.open(resolved, mode="r", errors="replace") as f:
            all_lines = await f.readlines()
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")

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
