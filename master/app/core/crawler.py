import asyncio
import logging
import os

logger = logging.getLogger(__name__)


async def crawl_directory(
    path: str,
    file_extensions: list[str] | None = None,
) -> list[str]:
    """Recursively walk a directory and return all file paths.

    Runs the blocking os.walk in a thread to avoid blocking the event loop.
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None, _crawl_sync, path, file_extensions
    )


def _crawl_sync(
    path: str,
    file_extensions: list[str] | None = None,
) -> list[str]:
    files: list[str] = []
    skipped_dirs = 0

    for dirpath, dirnames, filenames in os.walk(path):
        try:
            for filename in filenames:
                if file_extensions is not None:
                    _, ext = os.path.splitext(filename)
                    if ext.lower() not in file_extensions:
                        continue
                files.append(os.path.join(dirpath, filename))
        except PermissionError:
            skipped_dirs += 1
            logger.warning("Permission denied, skipping: %s", dirpath)
            continue

    if skipped_dirs > 0:
        logger.info(
            "Crawl complete: %d files found, %d directories skipped (permission denied)",
            len(files),
            skipped_dirs,
        )
    else:
        logger.info("Crawl complete: %d files found", len(files))

    return files
