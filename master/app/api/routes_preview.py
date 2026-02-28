from fastapi import APIRouter

router = APIRouter(prefix="/api/preview", tags=["preview"])


@router.get("")
async def preview_file(path: str, line: int):
    # TODO: implement file preview
    pass
