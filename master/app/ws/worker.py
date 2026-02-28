import json
import logging
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.coordinator import coordinator
from app.core.models import SearchResult, WorkerStatus

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/ws/worker")
async def worker_websocket(
    websocket: WebSocket,
    worker_id: str = Query(...),
    hostname: str = Query("unknown"),
):
    await websocket.accept()
    await coordinator.register_worker(worker_id, hostname, websocket)
    logger.info("Worker connected: %s (%s)", worker_id, hostname)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning("Invalid JSON from worker %s", worker_id)
                continue

            msg_type = data.get("type")

            if msg_type == "heartbeat":
                try:
                    await coordinator.handle_heartbeat(
                        worker_id=worker_id,
                        status=WorkerStatus(data["status"]),
                        files_processed=data.get("files_processed", 0),
                    )
                except (KeyError, ValueError) as e:
                    logger.warning("Malformed heartbeat from %s: %s", worker_id, e)

            elif msg_type == "result":
                try:
                    file_path = data["file_path"]
                    result = SearchResult(
                        file_path=file_path,
                        file_name=os.path.basename(file_path),
                        line_number=data["line_number"],
                        match_text=data["match_text"],
                        context_before=data.get("context_before", []),
                        context_after=data.get("context_after", []),
                        worker_id=worker_id,
                        timestamp=datetime.now(timezone.utc),
                    )
                    await coordinator.handle_worker_result(
                        worker_id=worker_id,
                        search_id=data["search_id"],
                        result=result,
                    )
                except (KeyError, ValueError) as e:
                    logger.warning("Malformed result from %s: %s", worker_id, e)

            elif msg_type == "task_complete":
                try:
                    await coordinator.handle_worker_task_complete(
                        worker_id=worker_id,
                        search_id=data["search_id"],
                        files_searched=data.get("files_searched", 0),
                        errors=data.get("errors", 0),
                    )
                except (KeyError, ValueError) as e:
                    logger.warning("Malformed task_complete from %s: %s", worker_id, e)

            elif msg_type == "file_error":
                try:
                    await coordinator.handle_file_error(
                        worker_id=worker_id,
                        search_id=data["search_id"],
                        file_path=data["file_path"],
                        error=data.get("error", "unknown"),
                    )
                except (KeyError, ValueError) as e:
                    logger.warning("Malformed file_error from %s: %s", worker_id, e)

            else:
                logger.warning(
                    "Unknown message type '%s' from worker %s", msg_type, worker_id
                )

    except WebSocketDisconnect:
        logger.info("Worker disconnected: %s", worker_id)
    except Exception:
        logger.exception("Error in worker %s websocket", worker_id)
    finally:
        await coordinator.unregister_worker(worker_id)
