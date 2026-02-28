# File search logic


async def search_file(
    file_path: str, query: str, mode: str, case_sensitive: bool
):
    """Search a single file for matches. Yields dicts with keys:
    line_number, match_text, context_before, context_after.

    This is a placeholder — the real implementation will use the extractors.
    """
    return
    yield  # make this an async generator
