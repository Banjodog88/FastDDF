from fastapi import APIRouter, HTTPException

from app.core.coordinator import coordinator
from app.core.models import SearchRequest, SearchResponse, SearchResult

router = APIRouter(prefix="/api/search", tags=["search"])


@router.post("", response_model=SearchResponse)
async def create_search(request: SearchRequest):
    try:
        return await coordinator.start_search(request)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/{search_id}", response_model=SearchResponse)
async def get_search(search_id: str):
    result = coordinator.get_search(search_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Search not found")
    return result


@router.get("/{search_id}/results", response_model=list[SearchResult])
async def get_search_results(search_id: str):
    results = coordinator.get_search_results(search_id)
    if results is None:
        raise HTTPException(status_code=404, detail="Search not found")
    return results


@router.delete("/{search_id}")
async def cancel_search(search_id: str):
    cancelled = await coordinator.cancel_search(search_id)
    if not cancelled:
        raise HTTPException(status_code=404, detail="Search not found or not active")
    return {"status": "cancelled"}
