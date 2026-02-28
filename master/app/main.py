from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_search import router as search_router
from app.api.routes_workers import router as workers_router
from app.api.routes_preview import router as preview_router
from app.core.coordinator import coordinator
from app.ws.dashboard import router as dashboard_ws_router
from app.ws.worker import router as worker_ws_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await coordinator.start()
    yield
    await coordinator.stop()


app = FastAPI(title="Fast DDF", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(search_router)
app.include_router(workers_router)
app.include_router(preview_router)
app.include_router(dashboard_ws_router)
app.include_router(worker_ws_router)

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
