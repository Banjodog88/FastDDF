# Fast DDF — Distributed Document Finder

## Project Specification v1.0

---

## 1. Overview

**Fast DDF** is a distributed file search system that parallelizes keyword searching across multiple worker nodes to dramatically reduce search times on large file systems. A central master server coordinates the work, distributes tasks to registered worker agents, and streams results in real-time to a web-based dashboard.

### 1.1 Problem Statement

Searching large shared file systems (NFS/SMB mounts containing millions of files) for specific keywords is slow when performed by a single machine. Fast DDF solves this by splitting the workload across multiple worker nodes that search concurrently and report results as they find them.

### 1.2 Core Principles

- **Speed through parallelism** — divide and conquer across N worker nodes for near-linear speedup
- **Real-time feedback** — results stream to the user as they are found, not after the entire search completes
- **Fault tolerance** — if a worker goes down, its unfinished work is reassigned automatically
- **Simplicity** — no authentication required; designed for trusted local network environments

---

## 2. Architecture

### 2.1 System Components

```
┌─────────────────────────────────────────────────┐
│                  Web Dashboard                   │
│         (Browser — React/HTML Frontend)          │
│  • Submit searches (path + keyword)              │
│  • Monitor connected workers                     │
│  • View streaming results with highlighting      │
└──────────────────────┬──────────────────────────┘
                       │ HTTP + WebSocket
                       ▼
┌─────────────────────────────────────────────────┐
│                 Master Server                     │
│            (API + Work Coordinator)              │
│  • Accepts search requests from dashboard        │
│  • Crawls target path to build file manifest     │
│  • Partitions file list across available workers  │
│  • Tracks worker health via heartbeats           │
│  • Reassigns work from failed workers            │
│  • Aggregates and forwards results to dashboard  │
└──────┬──────────┬──────────┬────────────────────┘
       │ WS       │ WS       │ WS
       ▼          ▼          ▼
┌──────────┐ ┌──────────┐ ┌──────────┐
│ Worker 1 │ │ Worker 2 │ │ Worker N │
│  Agent   │ │  Agent   │ │  Agent   │
│          │ │          │ │          │
│ Searches │ │ Searches │ │ Searches │
│ assigned │ │ assigned │ │ assigned │
│ files    │ │ files    │ │ files    │
└──────────┘ └──────────┘ └──────────┘
       │          │          │
       ▼          ▼          ▼
┌─────────────────────────────────────────────────┐
│         Shared File System (NFS / SMB)           │
│     All workers have read access to the same     │
│     mounted file system                          │
└─────────────────────────────────────────────────┘
```

### 2.2 Component Details

#### Master Server

The master server is the central coordinator. It exposes:

- **REST API** — for submitting searches, checking status, and managing workers
- **WebSocket endpoint (Dashboard)** — for streaming real-time results to the web UI
- **WebSocket endpoint (Workers)** — for communicating with worker agents (task assignment, result collection, heartbeats)

The master does NOT search files itself. Its sole job is coordination.

#### Worker Agent

A lightweight process installed on each machine that should participate in searching. On startup, it:

1. Connects to the master server via WebSocket
2. Registers itself (hostname, capabilities)
3. Waits for task assignments
4. When assigned a batch of files, searches them and streams results back to the master
5. Sends periodic heartbeats so the master knows it's alive

Workers must have read access to the shared file system mount.

#### Web Dashboard

A browser-based single-page application served by the master server. It provides:

- A search form (file path + keyword + search options)
- Live worker status panel (connected workers, their current state)
- Streaming search results with highlighted matches
- Search history for the current session

---

## 3. Functional Requirements

### 3.1 Search Capabilities

| Feature | Description |
|---------|-------------|
| **Exact string match** | Search for a literal string within file contents |
| **Case-insensitive match** | Toggle to ignore case during search |
| **Regex support** | Full regular expression pattern matching |
| **File content search** | Search inside file contents (primary mode) |
| **File name search** | Optionally also match against file names |

### 3.2 File Type Handling

The system attempts to extract and search text from **any file type**:

- **Plain text files** — searched directly (.txt, .log, .csv, .json, .xml, .yaml, .conf, .md, source code files)
- **PDF files** — text extracted using a PDF text extraction library
- **Office documents** — text extracted from .docx, .xlsx, .pptx using appropriate libraries
- **Binary files** — the system attempts extraction; if the file cannot be read as text, it is skipped and logged as "unsearchable"
- **Compressed archives** — future enhancement; v1 does not search inside .zip, .tar.gz, etc.

Each worker must have the necessary extraction libraries installed.

### 3.3 Search Result Format

Each result returned to the dashboard contains:

| Field | Description |
|-------|-------------|
| `file_path` | Absolute path to the file |
| `file_name` | Name of the file |
| `line_number` | Line number where the match was found (1-indexed) |
| `match_text` | The exact text that matched the query |
| `context_before` | 2 lines of text preceding the match |
| `context_after` | 2 lines of text following the match |
| `worker_id` | Which worker found this result |
| `timestamp` | When the match was found |

The dashboard highlights the matched text within the context snippet.

### 3.4 Work Distribution Strategy

When a search is submitted:

1. **Crawl phase** — The master server (or a designated worker) recursively lists all files under the specified path, filtering by any file type exclusions.
2. **Partition phase** — The file list is split into roughly equal batches, one per connected worker. Partitioning is done by file count (round-robin assignment) to ensure even distribution.
3. **Dispatch phase** — Each worker receives its batch of file paths and the search parameters (keyword, mode, options).
4. **Search phase** — Workers search their assigned files concurrently and stream results back as they find them.
5. **Completion phase** — When all workers report completion (or their work has been reassigned after failure), the search is marked as finished.

#### Partition Strategy Detail

- Files are assigned in **round-robin** order after randomizing the file list. This prevents pathological cases where one worker gets all the large files.
- If file size metadata is available, an alternative **size-weighted** distribution can be used to balance total bytes across workers rather than file count.
- The master retains the full assignment map so it can reassign work if a worker fails.

### 3.5 Fault Tolerance

- Workers send a **heartbeat** to the master every **5 seconds**.
- If a worker misses **3 consecutive heartbeats** (15 seconds), it is marked as **dead**.
- Any files assigned to a dead worker that have not yet been reported as searched are **reassigned** to the remaining active workers, split evenly among them.
- If a worker reconnects after being marked dead, it receives a cancellation signal for its previous task and may be assigned new work.
- If **all workers die** during a search, the search is marked as **failed** and the user is notified via the dashboard.

### 3.6 File Path Interaction

Since the dashboard runs in a browser, it cannot directly open local file paths for security reasons. The system provides the following options:

- **Clickable `file://` links** — works when the user's browser is on the same machine or has access to the same mount. The dashboard renders file paths as `file:///path/to/file` links.
- **Copy path button** — one-click copy of the full file path to clipboard.
- **File preview** — the master server can serve a read-only preview of the file with the matching line highlighted (via an API endpoint that reads the file and returns the relevant portion).

---

## 4. API Specification

### 4.1 REST Endpoints

#### Search

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/search` | Submit a new search |
| `GET` | `/api/search/:id` | Get search status and metadata |
| `GET` | `/api/search/:id/results` | Get all results found so far |
| `DELETE` | `/api/search/:id` | Cancel a running search |

**POST /api/search — Request Body:**

```json
{
  "path": "/mnt/shared/data",
  "query": "bomb",
  "mode": "exact",
  "case_sensitive": false,
  "include_filenames": true,
  "file_extensions": null,
  "max_results": null
}
```

- `mode` — one of `"exact"`, `"regex"`
- `case_sensitive` — boolean, default `false`
- `include_filenames` — also match against file names, default `false`
- `file_extensions` — optional array of extensions to limit search (e.g., `[".txt", ".log"]`), `null` means all files
- `max_results` — optional cap on total results, `null` means unlimited

**POST /api/search — Response:**

```json
{
  "search_id": "abc-123",
  "status": "crawling",
  "created_at": "2026-02-28T12:00:00Z"
}
```

#### Workers

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/workers` | List all connected workers and their status |
| `GET` | `/api/workers/:id` | Get details for a specific worker |

#### File Preview

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/preview?path=...&line=...` | Returns a snippet of the file around the given line |

### 4.2 WebSocket Channels

#### Dashboard WebSocket (`/ws/dashboard`)

The dashboard connects here to receive real-time updates. Messages from server to client:

```json
{ "type": "search_started", "search_id": "abc-123", "total_files": 15420, "worker_count": 4 }
{ "type": "result", "search_id": "abc-123", "file_path": "/mnt/shared/data/reports/q3.txt", "file_name": "q3.txt", "line_number": 42, "match_text": "bomb", "context_before": ["line 40 content", "line 41 content"], "context_after": ["line 43 content", "line 44 content"], "worker_id": "worker-2" }
{ "type": "progress", "search_id": "abc-123", "files_searched": 8200, "total_files": 15420, "results_found": 17 }
{ "type": "worker_failed", "worker_id": "worker-3", "reassigned_files": 412 }
{ "type": "search_complete", "search_id": "abc-123", "total_results": 34, "duration_ms": 12450 }
```

#### Worker WebSocket (`/ws/worker`)

Workers connect here and exchange messages with the master:

**Master → Worker:**

```json
{ "type": "task_assign", "search_id": "abc-123", "files": ["/path/file1.txt", "/path/file2.pdf", "..."], "query": "bomb", "mode": "exact", "case_sensitive": false }
{ "type": "task_cancel", "search_id": "abc-123" }
```

**Worker → Master:**

```json
{ "type": "heartbeat", "worker_id": "worker-1", "status": "searching", "files_processed": 120 }
{ "type": "result", "search_id": "abc-123", "file_path": "...", "line_number": 42, "match_text": "...", "context_before": ["..."], "context_after": ["..."] }
{ "type": "task_complete", "search_id": "abc-123", "files_searched": 3800, "errors": 2 }
{ "type": "file_error", "search_id": "abc-123", "file_path": "/path/corrupt.bin", "error": "Unable to extract text" }
```

---

## 5. Technology Stack

### 5.1 Recommended Stack

| Component | Technology | Rationale |
|-----------|-----------|-----------|
| **Master Server** | **Python 3.11+ with FastAPI** | Excellent async support, WebSocket handling, rapid development |
| **Worker Agent** | **Python 3.11+** | Consistent with master; rich ecosystem for text extraction |
| **Web Dashboard** | **React + TypeScript** | Component-based UI, excellent WebSocket integration |
| **Real-time Comms** | **WebSockets** | Bidirectional, low-latency streaming of results |
| **Text Extraction** | **textract / tika / pdfplumber** | Extract text from PDFs, Office docs, and other formats |
| **Task Queue** | **In-memory (master-managed)** | No external dependency; master tracks all state |

### 5.2 Why Python + FastAPI

- FastAPI natively supports async WebSockets and REST in a single application
- Python has the strongest ecosystem for text extraction from diverse file types (pdfplumber, python-docx, openpyxl, textract)
- asyncio allows the master to handle many concurrent WebSocket connections efficiently
- Type hints + Pydantic models provide self-documenting APIs with validation
- Workers can leverage multiprocessing for CPU-bound file searching within each node

### 5.3 Key Dependencies

**Master Server:**
- `fastapi` — API framework
- `uvicorn` — ASGI server
- `websockets` — WebSocket support (built into FastAPI)
- `pydantic` — data validation and serialization

**Worker Agent:**
- `websockets` — connect to master
- `pdfplumber` — PDF text extraction
- `python-docx` — Word document extraction
- `openpyxl` — Excel extraction
- `chardet` — encoding detection for unknown text files
- `magic` (python-magic) — file type detection

**Dashboard:**
- `react` — UI framework
- `typescript` — type safety
- `tailwindcss` — styling
- `react-query` — API state management

---

## 6. Dashboard UI Specification

### 6.1 Pages / Views

#### Home / Search Page

- **Search form** at the top:
  - Text input: "File system path" (e.g., `/mnt/shared/data`)
  - Text input: "Search query" (e.g., `bomb`)
  - Toggle: Case sensitive (default OFF)
  - Toggle: Regex mode (default OFF)
  - Toggle: Include file names (default OFF)
  - Optional: File extension filter (comma-separated)
  - Button: "Search"
- **Results area** below the form:
  - Live counter: "Found X results in Y files (Z of N files searched)"
  - Progress bar showing search completion percentage
  - Scrollable result cards, each showing:
    - File path (clickable `file://` link + copy button)
    - Line number badge
    - Context snippet with match highlighted in yellow/orange
    - Worker ID tag (subtle, for diagnostics)
  - Results appear in real-time as they stream in

#### Workers Page

- List of connected workers with:
  - Worker ID / hostname
  - Connection status (connected / searching / idle / dead)
  - Current task (if searching)
  - Files processed / assigned
  - Last heartbeat timestamp
- "Register New Worker" section:
  - Displays the master server's address and a one-line command to start a worker agent pointing at it (e.g., `fast-ddf-worker --master ws://192.168.1.10:8000/ws/worker`)

#### Search History (Session)

- List of previous searches in the current session
- Click to review results from completed searches

### 6.2 UI Behavior

- Results stream in one-by-one with a subtle animation
- A sound/visual notification when a new result arrives (optional, toggleable)
- If a worker fails, a toast notification appears: "Worker X disconnected — reassigning 412 files"
- Search can be cancelled mid-flight via a "Stop" button
- Empty state: helpful message when no workers are connected

---

## 7. Worker Agent Specification

### 7.1 Startup & Registration

```bash
# Installation (from PyPI or local package)
pip install fast-ddf-worker

# Start a worker
fast-ddf-worker --master ws://<master-ip>:8000/ws/worker --name "worker-1"
```

On startup, the worker:

1. Connects to the master WebSocket endpoint
2. Sends a registration message with its hostname and capabilities
3. Enters an idle loop, waiting for task assignments
4. Begins sending heartbeats every 5 seconds

### 7.2 Search Execution

When the worker receives a task:

1. Iterates through its assigned file list
2. For each file:
   a. Detects file type using `python-magic`
   b. Extracts text content (or reads directly for plain text)
   c. Searches line-by-line for the query
   d. For each match, immediately sends a result message back to the master
   e. Reports progress periodically (every 50 files or every 2 seconds)
3. Sends a `task_complete` message when finished

### 7.3 Text Extraction Pipeline

```
File → Detect type (magic) → Route to extractor:
  ├── Plain text (.txt, .log, .csv, .json, .xml, .yaml, .conf, code) → read directly
  ├── PDF (.pdf) → pdfplumber → text
  ├── Word (.docx) → python-docx → text
  ├── Excel (.xlsx) → openpyxl → text per cell
  ├── Other → attempt decode as UTF-8 → fallback chardet → skip if binary
  └── Error → log as unsearchable, continue to next file
```

### 7.4 Performance Considerations

- Workers use a **thread pool** (4–8 threads per worker) for concurrent file reading and searching
- Large files (>100MB) are read in streaming/chunked mode rather than loaded entirely into memory
- Binary files are detected early and skipped quickly
- File I/O is the bottleneck; extraction libraries are loaded once at startup

---

## 8. Non-Functional Requirements

### 8.1 Performance Targets

| Metric | Target |
|--------|--------|
| Result latency | < 500ms from match found to dashboard display |
| File throughput per worker | ~1,000 small text files/second |
| Worker registration | < 2 seconds from agent start to master registration |
| Max concurrent searches | 1 (v1 — sequential; v2 can add queuing) |
| Max workers | 50 (soft limit, bounded by master memory) |

### 8.2 Scalability

- Adding more workers should yield near-linear speedup for large file sets
- The master server is the bottleneck; it handles coordination only (no file I/O) to stay lightweight
- For extremely large file systems (100M+ files), the crawl phase itself may be distributed in a future version

### 8.3 Reliability

- Worker failures are handled automatically via heartbeat monitoring and task reassignment
- The master maintains an in-memory search state; if the master restarts, running searches are lost (acceptable for v1)
- Workers automatically attempt to reconnect to the master if the connection drops

### 8.4 Security

- **v1: No authentication** — the system is designed for trusted local networks
- The file preview API only serves read-only content from the searched path
- Path traversal attacks are mitigated by validating that requested paths fall within the user-specified search root
- Future: API key authentication for workers, basic login for the dashboard

### 8.5 Logging

- Master logs all search requests, worker registrations, failures, and reassignments
- Workers log files searched, errors encountered, and connection status
- Log level configurable (DEBUG, INFO, WARN, ERROR)

---

## 9. Project Structure

```
fast-ddf/
├── master/
│   ├── app/
│   │   ├── main.py              # FastAPI app entry point
│   │   ├── api/
│   │   │   ├── routes_search.py # Search REST endpoints
│   │   │   ├── routes_workers.py# Worker REST endpoints
│   │   │   └── routes_preview.py# File preview endpoint
│   │   ├── ws/
│   │   │   ├── dashboard.py     # Dashboard WebSocket handler
│   │   │   └── worker.py        # Worker WebSocket handler
│   │   ├── core/
│   │   │   ├── coordinator.py   # Work distribution & tracking
│   │   │   ├── crawler.py       # File system crawling
│   │   │   └── models.py        # Pydantic models
│   │   └── config.py            # Configuration
│   ├── requirements.txt
│   └── Dockerfile
├── worker/
│   ├── agent/
│   │   ├── main.py              # Worker entry point
│   │   ├── searcher.py          # File search logic
│   │   ├── extractors/
│   │   │   ├── text.py          # Plain text reader
│   │   │   ├── pdf.py           # PDF extractor
│   │   │   ├── office.py        # Word/Excel extractor
│   │   │   └── fallback.py      # Binary detection & fallback
│   │   └── connection.py        # WebSocket client to master
│   ├── requirements.txt
│   └── Dockerfile
├── dashboard/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── pages/
│   │   │   ├── SearchPage.tsx
│   │   │   ├── WorkersPage.tsx
│   │   │   └── HistoryPage.tsx
│   │   ├── components/
│   │   │   ├── SearchForm.tsx
│   │   │   ├── ResultCard.tsx
│   │   │   ├── ProgressBar.tsx
│   │   │   └── WorkerList.tsx
│   │   └── hooks/
│   │       └── useWebSocket.ts
│   ├── package.json
│   └── Dockerfile
├── docker-compose.yml           # Spin up master + dashboard together
├── README.md
└── docs/
    └── specification.md         # This document
```

---

## 10. Deployment

### 10.1 Docker Compose (Recommended)

```yaml
# docker-compose.yml
services:
  master:
    build: ./master
    ports:
      - "8000:8000"
    volumes:
      - /mnt/shared:/mnt/shared:ro   # Mount the shared filesystem read-only
    environment:
      - LOG_LEVEL=INFO

  dashboard:
    build: ./dashboard
    ports:
      - "3000:3000"
    depends_on:
      - master

  # Workers run separately on each machine that has the shared mount
```

### 10.2 Worker Deployment

Workers are deployed independently on each participating machine:

```bash
# Option 1: Direct install
pip install fast-ddf-worker
fast-ddf-worker --master ws://master-host:8000/ws/worker

# Option 2: Docker
docker run --network host -v /mnt/shared:/mnt/shared:ro fast-ddf-worker \
  --master ws://master-host:8000/ws/worker
```

---

## 11. Future Enhancements (Out of Scope for v1)

- **Concurrent searches** — queue multiple searches and run them in parallel
- **Search inside archives** — decompress and search .zip, .tar.gz contents
- **Indexing mode** — pre-index the file system for instant repeat searches
- **Search profiles** — save and reuse common search configurations
- **API key authentication** — secure worker registration and dashboard access
- **Distributed crawling** — parallelize the initial file listing across workers
- **Result export** — download results as CSV or JSON
- **Email/webhook notifications** — alert when a search completes
- **File change monitoring** — watch for new/modified files and re-search automatically

---

## 12. Glossary

| Term | Definition |
|------|-----------|
| **Master** | Central server that coordinates searches, distributes work, and serves the dashboard |
| **Worker / Node** | A process running on a machine with file system access that performs actual file searching |
| **Heartbeat** | Periodic message from worker to master indicating it is still alive |
| **Crawl** | The phase where the file system is scanned to build a list of files to search |
| **Partition** | The process of splitting the file list into batches for each worker |
| **Context** | Lines of text surrounding a match, shown for readability |
| **DDF** | Distributed Document Finder |
