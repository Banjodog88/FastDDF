from fastapi import APIRouter

from app.core.models import SearchRequest, SearchResponse, SearchResult

router = APIRouter(prefix="/api/search", tags=["search"])


@router.post("", response_model=SearchResponse)
async def create_search(request: SearchRequest):
    # TODO: implement search creation
    pass


@router.get("/{search_id}", response_model=SearchResponse)
async def get_search(search_id: str):
    # TODO: implement search status
    pass


@router.get("/{search_id}/results", response_model=list[SearchResult])
async def get_search_results(search_id: str):
    # TODO: implement results retrieval
    pass


@router.delete("/{search_id}")
async def cancel_search(search_id: str):
    # TODO: implement search cancellation
    pass
