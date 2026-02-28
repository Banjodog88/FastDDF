from fastapi import APIRouter, HTTPException

from app.core.coordinator import coordinator
from app.core.models import WorkerInfo

router = APIRouter(prefix="/api/workers", tags=["workers"])


@router.get("", response_model=list[WorkerInfo])
async def list_workers():
    return coordinator.get_workers()


@router.get("/{worker_id}", response_model=WorkerInfo)
async def get_worker(worker_id: str):
    worker = coordinator.get_worker(worker_id)
    if worker is None:
        raise HTTPException(status_code=404, detail="Worker not found")
    return worker
