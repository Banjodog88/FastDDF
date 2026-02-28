from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel


# --- Enums ---


class SearchMode(str, Enum):
    exact = "exact"
    regex = "regex"


class SearchStatus(str, Enum):
    crawling = "crawling"
    searching = "searching"
    completed = "completed"
    cancelled = "cancelled"
    failed = "failed"


class WorkerStatus(str, Enum):
    idle = "idle"
    searching = "searching"
    connected = "connected"
    dead = "dead"


# --- REST Models ---


class SearchRequest(BaseModel):
    path: str
    query: str
    mode: SearchMode = SearchMode.exact
    case_sensitive: bool = False
    include_filenames: bool = False
    file_extensions: list[str] | None = None
    max_results: int | None = None


class SearchResponse(BaseModel):
    search_id: str
    status: SearchStatus
    created_at: datetime


class SearchResult(BaseModel):
    file_path: str
    file_name: str
    line_number: int
    match_text: str
    context_before: list[str]
    context_after: list[str]
    worker_id: str
    timestamp: datetime


class WorkerInfo(BaseModel):
    worker_id: str
    hostname: str
    status: WorkerStatus
    current_search_id: str | None = None
    files_processed: int = 0
    files_assigned: int = 0
    last_heartbeat: datetime | None = None


# --- Dashboard WebSocket Messages (Master → Dashboard) ---


class DashboardSearchStarted(BaseModel):
    type: Literal["search_started"] = "search_started"
    search_id: str
    total_files: int
    worker_count: int


class DashboardResult(BaseModel):
    type: Literal["result"] = "result"
    search_id: str
    file_path: str
    file_name: str
    line_number: int
    match_text: str
    context_before: list[str]
    context_after: list[str]
    worker_id: str


class DashboardProgress(BaseModel):
    type: Literal["progress"] = "progress"
    search_id: str
    files_searched: int
    total_files: int
    results_found: int


class DashboardWorkerFailed(BaseModel):
    type: Literal["worker_failed"] = "worker_failed"
    worker_id: str
    reassigned_files: int


class DashboardSearchComplete(BaseModel):
    type: Literal["search_complete"] = "search_complete"
    search_id: str
    total_results: int
    duration_ms: int


# --- Worker WebSocket Messages (Master → Worker) ---


class TaskAssign(BaseModel):
    type: Literal["task_assign"] = "task_assign"
    search_id: str
    files: list[str]
    query: str
    mode: SearchMode
    case_sensitive: bool


class TaskCancel(BaseModel):
    type: Literal["task_cancel"] = "task_cancel"
    search_id: str


# --- Worker WebSocket Messages (Worker → Master) ---


class WorkerHeartbeat(BaseModel):
    type: Literal["heartbeat"] = "heartbeat"
    worker_id: str
    status: WorkerStatus
    files_processed: int


class WorkerResult(BaseModel):
    type: Literal["result"] = "result"
    search_id: str
    file_path: str
    line_number: int
    match_text: str
    context_before: list[str]
    context_after: list[str]


class WorkerTaskComplete(BaseModel):
    type: Literal["task_complete"] = "task_complete"
    search_id: str
    files_searched: int
    errors: int


class WorkerFileError(BaseModel):
    type: Literal["file_error"] = "file_error"
    search_id: str
    file_path: str
    error: str
