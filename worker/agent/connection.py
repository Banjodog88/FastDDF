import asyncio
import json
import logging
import socket
import uuid

import websockets

from agent.searcher import search_file

logger = logging.getLogger(__name__)

HEARTBEAT_INTERVAL = 5.0
RECONNECT_BASE_DELAY = 1.0
RECONNECT_MAX_DELAY = 30.0


class WorkerConnection:
    """WebSocket client that connects to the master and processes search tasks."""

    def __init__(
        self,
        master_url: str,
        worker_id: str | None = None,
        hostname: str | None = None,
    ):
        self.master_url = master_url.rstrip("/")
        self.worker_id = worker_id or str(uuid.uuid4())
        self.hostname = hostname or socket.gethostname()

        self._ws: websockets.WebSocketClientProtocol | None = None
        self._status = "idle"
        self._files_processed = 0
        self._cancel_event = asyncio.Event()
        self._search_task: asyncio.Task | None = None
        self._running = True

    # --- Public API ---

    async def run(self) -> None:
        """Main loop: connect to master, reconnect on failure with exponential backoff."""
        delay = RECONNECT_BASE_DELAY

        while self._running:
            try:
                await self._connect()
                delay = RECONNECT_BASE_DELAY  # reset on successful connection
            except (
                websockets.ConnectionClosed,
                websockets.InvalidURI,
                websockets.InvalidStatus,
                OSError,
            ) as e:
                logger.warning("Connection lost: %s", e)
            except Exception:
                logger.exception("Unexpected error in connection loop")

            if not self._running:
                break

            logger.info("Reconnecting in %.1fs...", delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, RECONNECT_MAX_DELAY)

    async def stop(self) -> None:
        """Shut down the worker connection gracefully."""
        self._running = False
        self._cancel_event.set()
        if self._search_task and not self._search_task.done():
            self._search_task.cancel()
        if self._ws:
            await self._ws.close()

    # --- Connection lifecycle ---

    async def _connect(self) -> None:
        url = f"{self.master_url}/ws/worker?worker_id={self.worker_id}&hostname={self.hostname}"
        logger.info("Connecting to %s", url)

        async with websockets.connect(url) as ws:
            self._ws = ws
            self._status = "idle"
            logger.info("Connected as worker %s", self.worker_id)

            heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            try:
                async for raw in ws:
                    try:
                        data = json.loads(raw)
                    except json.JSONDecodeError:
                        logger.warning("Invalid JSON from master: %s", raw[:100])
                        continue
                    await self._handle_message(data)
            finally:
                heartbeat_task.cancel()
                try:
                    await heartbeat_task
                except asyncio.CancelledError:
                    pass
                self._ws = None

    # --- Heartbeat ---

    async def _heartbeat_loop(self) -> None:
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            if self._ws is None:
                return
            try:
                await self._send({
                    "type": "heartbeat",
                    "worker_id": self.worker_id,
                    "status": self._status,
                    "files_processed": self._files_processed,
                })
            except websockets.ConnectionClosed:
                return

    # --- Message handling ---

    async def _handle_message(self, data: dict) -> None:
        msg_type = data.get("type")

        if msg_type == "task_assign":
            # Cancel any in-flight search before starting a new one
            if self._search_task and not self._search_task.done():
                self._cancel_event.set()
                self._search_task.cancel()
                try:
                    await self._search_task
                except asyncio.CancelledError:
                    pass

            self._cancel_event.clear()
            self._search_task = asyncio.create_task(self._execute_search(data))

        elif msg_type == "task_cancel":
            logger.info("Task cancel received for search %s", data.get("search_id"))
            self._cancel_event.set()
            if self._search_task and not self._search_task.done():
                self._search_task.cancel()
                try:
                    await self._search_task
                except asyncio.CancelledError:
                    pass
            self._status = "idle"

        else:
            logger.warning("Unknown message type from master: %s", msg_type)

    # --- Search execution ---

    async def _execute_search(self, task: dict) -> None:
        search_id = task["search_id"]
        files = task["files"]
        query = task["query"]
        mode = task["mode"]
        case_sensitive = task["case_sensitive"]

        self._status = "searching"
        self._files_processed = 0
        files_searched = 0
        errors = 0

        logger.info(
            "Search %s: processing %d files (query=%r, mode=%s)",
            search_id, len(files), query, mode,
        )

        for file_path in files:
            if self._cancel_event.is_set():
                logger.info("Search %s cancelled, stopping", search_id)
                break

            try:
                async for match in search_file(file_path, query, mode, case_sensitive):
                    if self._cancel_event.is_set():
                        break
                    await self._send({
                        "type": "result",
                        "search_id": search_id,
                        "file_path": file_path,
                        "line_number": match["line_number"],
                        "match_text": match["match_text"],
                        "context_before": match.get("context_before", []),
                        "context_after": match.get("context_after", []),
                    })

                files_searched += 1
                self._files_processed = files_searched

            except Exception as e:
                logger.warning("Error searching %s: %s", file_path, e)
                errors += 1
                try:
                    await self._send({
                        "type": "file_error",
                        "search_id": search_id,
                        "file_path": file_path,
                        "error": str(e),
                    })
                except websockets.ConnectionClosed:
                    return

        # Send task_complete unless connection is dead
        try:
            await self._send({
                "type": "task_complete",
                "search_id": search_id,
                "files_searched": files_searched,
                "errors": errors,
            })
        except websockets.ConnectionClosed:
            return

        self._status = "idle"
        logger.info(
            "Search %s done: %d files searched, %d errors",
            search_id, files_searched, errors,
        )

    # --- Transport ---

    async def _send(self, msg: dict) -> None:
        if self._ws is None:
            raise websockets.ConnectionClosed(None, None)
        await self._ws.send(json.dumps(msg))
