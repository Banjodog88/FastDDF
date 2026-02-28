import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.coordinator import coordinator

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/ws/dashboard")
async def dashboard_websocket(websocket: WebSocket):
    await websocket.accept()
    coordinator.add_dashboard(websocket)
    logger.info("Dashboard client connected")

    try:
        while True:
            # Dashboards are receive-only; keep connection alive by
            # waiting for any client message (ping/pong or close).
            await websocket.receive_text()
    except WebSocketDisconnect:
        logger.info("Dashboard client disconnected")
    except Exception:
        logger.exception("Error in dashboard websocket")
    finally:
        coordinator.remove_dashboard(websocket)
