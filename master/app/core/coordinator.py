import asyncio
import logging
import os
import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import WebSocket

from app.core.crawler import crawl_directory
from app.core.models import (
    DashboardProgress,
    DashboardResult,
    DashboardSearchComplete,
    DashboardSearchStarted,
    DashboardWorkerFailed,
    SearchRequest,
    SearchResponse,
    SearchResult,
    SearchStatus,
    TaskAssign,
    TaskCancel,
    WorkerInfo,
    WorkerStatus,
)

logger = logging.getLogger(__name__)


# --- Internal state containers ---


@dataclass
class WorkerState:
    worker_id: str
    hostname: str
    websocket: WebSocket
    status: WorkerStatus = WorkerStatus.connected
    assigned_files: list[str] = field(default_factory=list)
    completed_files: set[str] = field(default_factory=set)
    files_processed: int = 0
    last_heartbeat: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class SearchState:
    search_id: str
    request: SearchRequest
    status: SearchStatus = SearchStatus.crawling
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    all_files: list[str] = field(default_factory=list)
    assignment_map: dict[str, list[str]] = field(default_factory=dict)
    completed_files: set[str] = field(default_factory=set)
    errored_files: set[str] = field(default_factory=set)
    results: list[SearchResult] = field(default_factory=list)
    files_searched: int = 0


# --- Main coordinator ---


class SearchCoordinator:
    HEARTBEAT_INTERVAL = 5.0
    HEARTBEAT_TIMEOUT = 15.0

    def __init__(self) -> None:
        self._workers: dict[str, WorkerState] = {}
        self._searches: dict[str, SearchState] = {}
        self._active_search_id: str | None = None
        self._dashboard_connections: set[WebSocket] = set()
        self._heartbeat_task: asyncio.Task | None = None

    # --- Lifecycle ---

    async def start(self) -> None:
        if self._heartbeat_task is None:
            self._heartbeat_task = asyncio.create_task(self._heartbeat_monitor())
            logger.info("Coordinator started")

    async def stop(self) -> None:
        if self._heartbeat_task is not None:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
            self._heartbeat_task = None
            logger.info("Coordinator stopped")

    # --- Worker management ---

    async def register_worker(
        self, worker_id: str, hostname: str, websocket: WebSocket
    ) -> None:
        existing = self._workers.get(worker_id)

        # Reconnection: if the worker was dead, cancel any stale task
        if existing and existing.status == WorkerStatus.dead:
            if self._active_search_id:
                try:
                    await websocket.send_text(
                        TaskCancel(search_id=self._active_search_id).model_dump_json()
                    )
                except Exception:
                    pass

        self._workers[worker_id] = WorkerState(
            worker_id=worker_id,
            hostname=hostname,
            websocket=websocket,
        )
        logger.info("Worker registered: %s (%s)", worker_id, hostname)

    async def unregister_worker(self, worker_id: str) -> None:
        worker = self._workers.get(worker_id)
        if worker is None:
            return
        worker.status = WorkerStatus.dead
        logger.info("Worker unregistered: %s", worker_id)
        await self._handle_worker_failure(worker_id)

    def get_workers(self) -> list[WorkerInfo]:
        return [self._worker_info(w) for w in self._workers.values()]

    def get_worker(self, worker_id: str) -> WorkerInfo | None:
        worker = self._workers.get(worker_id)
        if worker is None:
            return None
        return self._worker_info(worker)

    def _worker_info(self, w: WorkerState) -> WorkerInfo:
        current_search_id = None
        if w.status == WorkerStatus.searching and self._active_search_id:
            current_search_id = self._active_search_id
        return WorkerInfo(
            worker_id=w.worker_id,
            hostname=w.hostname,
            status=w.status,
            current_search_id=current_search_id,
            files_processed=w.files_processed,
            files_assigned=len(w.assigned_files),
            last_heartbeat=w.last_heartbeat,
        )

    # --- Dashboard management ---

    def add_dashboard(self, websocket: WebSocket) -> None:
        self._dashboard_connections.add(websocket)
        logger.info("Dashboard connected (total: %d)", len(self._dashboard_connections))

    def remove_dashboard(self, websocket: WebSocket) -> None:
        self._dashboard_connections.discard(websocket)
        logger.info(
            "Dashboard disconnected (total: %d)", len(self._dashboard_connections)
        )

    async def _broadcast_to_dashboards(self, message: str) -> None:
        dead: list[WebSocket] = []
        for ws in self._dashboard_connections:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._dashboard_connections.discard(ws)

    # --- Search orchestration ---

    async def start_search(self, request: SearchRequest) -> SearchResponse:
        if self._active_search_id is not None:
            search = self._searches.get(self._active_search_id)
            if search and search.status in (
                SearchStatus.crawling,
                SearchStatus.searching,
            ):
                raise ValueError("A search is already active")

        search_id = str(uuid.uuid4())
        search = SearchState(search_id=search_id, request=request)
        self._searches[search_id] = search
        self._active_search_id = search_id

        asyncio.create_task(self._run_search(search_id))

        return SearchResponse(
            search_id=search_id,
            status=search.status,
            created_at=search.created_at,
        )

    async def _run_search(self, search_id: str) -> None:
        search = self._searches.get(search_id)
        if search is None:
            return

        try:
            # Phase 1: Crawl
            files = await crawl_directory(
                search.request.path, search.request.file_extensions
            )
            search.all_files = files
            logger.info("Search %s: crawled %d files", search_id, len(files))

            if not files:
                search.status = SearchStatus.completed
                self._active_search_id = None
                await self._broadcast_to_dashboards(
                    DashboardSearchComplete(
                        search_id=search_id,
                        total_results=0,
                        duration_ms=0,
                    ).model_dump_json()
                )
                return

            # Phase 2: Check for available workers
            alive_workers = [
                w
                for w in self._workers.values()
                if w.status != WorkerStatus.dead
            ]
            if not alive_workers:
                search.status = SearchStatus.failed
                self._active_search_id = None
                logger.error("Search %s: no workers available", search_id)
                await self._broadcast_to_dashboards(
                    DashboardSearchComplete(
                        search_id=search_id,
                        total_results=0,
                        duration_ms=0,
                    ).model_dump_json()
                )
                return

            # Phase 3: Partition and dispatch
            search.status = SearchStatus.searching
            assignment = self._partition_files(
                files, [w.worker_id for w in alive_workers]
            )
            search.assignment_map = assignment

            for worker_id, assigned_files in assignment.items():
                worker = self._workers.get(worker_id)
                if worker is None:
                    logger.warning("Worker %s disappeared before dispatch", worker_id)
                    continue
                worker.assigned_files = assigned_files
                worker.completed_files.clear()
                worker.files_processed = 0
                worker.status = WorkerStatus.searching

                task = TaskAssign(
                    search_id=search_id,
                    files=assigned_files,
                    query=search.request.query,
                    mode=search.request.mode,
                    case_sensitive=search.request.case_sensitive,
                )
                try:
                    await worker.websocket.send_text(task.model_dump_json())
                except Exception:
                    logger.error(
                        "Failed to send task to worker %s", worker_id
                    )
                    await self._handle_worker_failure(worker_id)

            await self._broadcast_to_dashboards(
                DashboardSearchStarted(
                    search_id=search_id,
                    total_files=len(files),
                    worker_count=len(assignment),
                ).model_dump_json()
            )

        except Exception:
            logger.exception("Search %s: unexpected error during setup", search_id)
            search.status = SearchStatus.failed
            self._active_search_id = None
            await self._broadcast_to_dashboards(
                DashboardSearchComplete(
                    search_id=search_id,
                    total_results=0,
                    duration_ms=0,
                ).model_dump_json()
            )

    def _partition_files(
        self, files: list[str], worker_ids: list[str]
    ) -> dict[str, list[str]]:
        shuffled = files.copy()
        random.shuffle(shuffled)
        assignment: dict[str, list[str]] = {wid: [] for wid in worker_ids}
        for i, f in enumerate(shuffled):
            wid = worker_ids[i % len(worker_ids)]
            assignment[wid].append(f)
        return assignment

    # --- Incoming worker messages ---

    def _compute_files_searched(self, search: SearchState) -> int:
        """Compute live files-searched count from workers assigned to this search."""
        total = 0
        for worker_id in search.assignment_map:
            worker = self._workers.get(worker_id)
            if worker is not None:
                total += worker.files_processed
        return total

    async def handle_heartbeat(
        self, worker_id: str, status: WorkerStatus, files_processed: int
    ) -> None:
        worker = self._workers.get(worker_id)
        if worker is None:
            return
        worker.last_heartbeat = datetime.now(timezone.utc)
        worker.files_processed = files_processed
        if worker.status != WorkerStatus.dead:
            worker.status = status

        # Broadcast progress on heartbeat if a search is active
        if self._active_search_id:
            search = self._searches.get(self._active_search_id)
            if search and search.status == SearchStatus.searching:
                await self._broadcast_to_dashboards(
                    DashboardProgress(
                        search_id=search.search_id,
                        files_searched=self._compute_files_searched(search),
                        total_files=len(search.all_files),
                        results_found=len(search.results),
                    ).model_dump_json()
                )

    async def handle_worker_result(
        self, worker_id: str, search_id: str, result: SearchResult
    ) -> None:
        search = self._searches.get(search_id)
        if search is None:
            return

        search.results.append(result)

        # Broadcast result to dashboards
        await self._broadcast_to_dashboards(
            DashboardResult(
                search_id=search_id,
                file_path=result.file_path,
                file_name=result.file_name,
                line_number=result.line_number,
                match_text=result.match_text,
                context_before=result.context_before,
                context_after=result.context_after,
                worker_id=result.worker_id,
            ).model_dump_json()
        )

        # Broadcast progress using live worker counts
        await self._broadcast_to_dashboards(
            DashboardProgress(
                search_id=search_id,
                files_searched=self._compute_files_searched(search),
                total_files=len(search.all_files),
                results_found=len(search.results),
            ).model_dump_json()
        )

    async def handle_worker_task_complete(
        self, worker_id: str, search_id: str, files_searched: int, errors: int
    ) -> None:
        search = self._searches.get(search_id)
        if search is None:
            return

        worker = self._workers.get(worker_id)
        if worker is None:
            return

        # Mark all assigned files as completed for this worker
        for f in worker.assigned_files:
            search.completed_files.add(f)
        worker.completed_files = set(worker.assigned_files)
        worker.files_processed = files_searched
        worker.status = WorkerStatus.idle

        search.files_searched += files_searched

        logger.info(
            "Worker %s completed: %d files searched, %d errors",
            worker_id,
            files_searched,
            errors,
        )

        await self._check_search_complete(search_id)

    async def handle_file_error(
        self, worker_id: str, search_id: str, file_path: str, error: str
    ) -> None:
        search = self._searches.get(search_id)
        if search is None:
            return

        search.errored_files.add(file_path)
        search.completed_files.add(file_path)
        logger.warning(
            "File error from worker %s: %s — %s", worker_id, file_path, error
        )

    # --- Search control ---

    async def cancel_search(self, search_id: str) -> str | None:
        """Cancel a search. Returns None if not found, or the final status string."""
        search = self._searches.get(search_id)
        if search is None:
            return None

        if search.status not in (SearchStatus.crawling, SearchStatus.searching):
            return search.status.value

        search.status = SearchStatus.cancelled

        cancel_msg = TaskCancel(search_id=search_id).model_dump_json()
        for worker_id in search.assignment_map:
            worker = self._workers.get(worker_id)
            if worker and worker.status != WorkerStatus.dead:
                try:
                    await worker.websocket.send_text(cancel_msg)
                except Exception:
                    pass
                worker.status = WorkerStatus.idle

        if self._active_search_id == search_id:
            self._active_search_id = None

        logger.info("Search %s cancelled", search_id)
        return "cancelled"

    def get_search(self, search_id: str) -> SearchResponse | None:
        search = self._searches.get(search_id)
        if search is None:
            return None
        return SearchResponse(
            search_id=search.search_id,
            status=search.status,
            created_at=search.created_at,
        )

    def get_search_results(self, search_id: str) -> list[SearchResult] | None:
        search = self._searches.get(search_id)
        if search is None:
            return None
        return list(search.results)

    # --- Heartbeat monitoring ---

    async def _heartbeat_monitor(self) -> None:
        while True:
            await asyncio.sleep(self.HEARTBEAT_INTERVAL)
            now = datetime.now(timezone.utc)
            for worker_id, worker in list(self._workers.items()):
                if worker.status == WorkerStatus.dead:
                    continue
                elapsed = (now - worker.last_heartbeat).total_seconds()
                if elapsed > self.HEARTBEAT_TIMEOUT:
                    logger.warning(
                        "Worker %s heartbeat timeout (%.1fs)", worker_id, elapsed
                    )
                    worker.status = WorkerStatus.dead
                    await self._handle_worker_failure(worker_id)

    # --- Failure handling ---

    async def _handle_worker_failure(self, worker_id: str) -> None:
        if self._active_search_id is None:
            return

        search = self._searches.get(self._active_search_id)
        if search is None or search.status != SearchStatus.searching:
            return

        worker = self._workers.get(worker_id)
        if worker is None:
            return

        # Compute unfinished files for this worker
        unfinished = [
            f for f in worker.assigned_files if f not in worker.completed_files
        ]
        if not unfinished:
            return

        # Find surviving workers
        survivors = [
            w
            for w in self._workers.values()
            if w.status != WorkerStatus.dead and w.worker_id != worker_id
        ]

        if not survivors:
            search.status = SearchStatus.failed
            self._active_search_id = None
            logger.error(
                "Search %s failed: no surviving workers to reassign %d files",
                search.search_id,
                len(unfinished),
            )
            return

        # Redistribute unfinished files round-robin to survivors
        reassignment = self._partition_files(
            unfinished, [w.worker_id for w in survivors]
        )

        for surv_id, files in reassignment.items():
            if not files:
                continue
            surv = self._workers.get(surv_id)
            if surv is None:
                continue
            surv.assigned_files.extend(files)
            search.assignment_map.setdefault(surv_id, []).extend(files)
            surv.status = WorkerStatus.searching

            task = TaskAssign(
                search_id=search.search_id,
                files=files,
                query=search.request.query,
                mode=search.request.mode,
                case_sensitive=search.request.case_sensitive,
            )
            try:
                await surv.websocket.send_text(task.model_dump_json())
            except Exception:
                logger.error("Failed to reassign to worker %s", surv_id)

        # Remove failed worker from assignment map
        search.assignment_map.pop(worker_id, None)

        await self._broadcast_to_dashboards(
            DashboardWorkerFailed(
                worker_id=worker_id,
                reassigned_files=len(unfinished),
            ).model_dump_json()
        )

        logger.info(
            "Worker %s failed: %d files reassigned to %d survivors",
            worker_id,
            len(unfinished),
            len(survivors),
        )

    # --- Completion check ---

    async def _check_search_complete(self, search_id: str) -> None:
        search = self._searches.get(search_id)
        if search is None or search.status != SearchStatus.searching:
            return

        if len(search.completed_files) >= len(search.all_files):
            search.status = SearchStatus.completed
            elapsed = datetime.now(timezone.utc) - search.created_at
            duration_ms = int(elapsed.total_seconds() * 1000)

            if self._active_search_id == search_id:
                self._active_search_id = None

            await self._broadcast_to_dashboards(
                DashboardSearchComplete(
                    search_id=search_id,
                    total_results=len(search.results),
                    duration_ms=duration_ms,
                ).model_dump_json()
            )

            logger.info(
                "Search %s complete: %d results in %dms",
                search_id,
                len(search.results),
                duration_ms,
            )


# Module-level singleton
coordinator = SearchCoordinator()
