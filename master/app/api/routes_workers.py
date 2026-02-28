from fastapi import APIRouter

from app.core.models import WorkerInfo

router = APIRouter(prefix="/api/workers", tags=["workers"])


@router.get("", response_model=list[WorkerInfo])
async def list_workers():
    # TODO: implement worker listing
    pass


@router.get("/{worker_id}", response_model=WorkerInfo)
async def get_worker(worker_id: str):
    # TODO: implement worker details
    pass
