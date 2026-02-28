# Fast DDF — Distributed Document Finder

A distributed file search system that parallelizes keyword searching across multiple worker nodes. A central master server coordinates searches, distributes work to workers via WebSocket, and streams results to a real-time React dashboard.

See `docs/Fast_DDF_Specification.md` for the full specification.

## Architecture

```
┌─────────────┐     REST / WS      ┌──────────────┐      WS       ┌──────────┐
│  Dashboard   │ ◄────────────────► │    Master     │ ◄───────────► │ Worker 1 │
│  (React)     │   real-time        │  (FastAPI)    │  task_assign  │          │
└─────────────┘   streaming         │               │  results      └──────────┘
                                    │  Coordinator  │
                                    │  • crawl dir  │      WS       ┌──────────┐
                                    │  • partition   │ ◄───────────► │ Worker 2 │
                                    │  • reassign    │               │          │
                                    └──────────────┘               └──────────┘
```

- **Master** — FastAPI server with REST API and WebSocket endpoints. Crawls directories, partitions files across workers, collects results, handles worker failures by reassigning files to survivors.
- **Workers** — Stateless agents that connect to the master via WebSocket. Search assigned files using text/regex matching with support for plain text, PDF, Word, and Excel files.
- **Dashboard** — React + TypeScript + Tailwind app. Submits searches via REST, receives real-time results and progress via WebSocket.

## Project Structure

```
FastDDF/
├── master/                  # FastAPI master server
│   └── app/
│       ├── main.py          # App entry point, CORS, lifespan
│       ├── api/             # REST routes (search, workers, preview)
│       ├── core/            # Coordinator, models, crawler
│       └── ws/              # WebSocket handlers (worker, dashboard)
├── worker/                  # Worker agent
│   └── agent/
│       ├── main.py          # CLI entry point
│       ├── connection.py    # WebSocket client with auto-reconnect
│       ├── searcher.py      # File search engine (exact/regex)
│       └── extractors/      # Text, PDF, Word, Excel extractors
├── dashboard/               # React dashboard
│   └── src/
│       ├── pages/           # SearchPage, WorkersPage
│       ├── components/      # SearchForm, ResultCard, ProgressBar
│       └── hooks/           # useWebSocket
├── tests/                   # Integration tests + test data
├── docker-compose.yml       # Full stack orchestration
└── docs/                    # Specification
```

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+ (for dashboard)

### 1. Start the Master

```bash
cd master
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Start Workers

```bash
cd worker
pip install -r requirements.txt
python -m agent.main --master ws://localhost:8000 --name worker-1
# In another terminal:
python -m agent.main --master ws://localhost:8000 --name worker-2
```

### 3. Start the Dashboard

```bash
cd dashboard
npm install
npm run dev
# Opens at http://localhost:3000
```

### Docker

```bash
docker-compose up --build
# Dashboard at http://localhost:3000
# API at http://localhost:3000/api/
```

## Configuration

### Master

The master runs on port 8000 by default. Configure via uvicorn CLI flags:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

### Worker

| Flag | Default | Description |
|------|---------|-------------|
| `--master` | `ws://localhost:8000` | Master server WebSocket URL |
| `--name` | auto-generated UUID | Worker identifier |
| `--log-level` | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |

Workers auto-reconnect with exponential backoff (1s to 30s) if the master goes down.

### Supported File Types

| Type | Extensions | Extractor |
|------|-----------|-----------|
| Plain text | .txt, .log, .md, .csv, .json, .xml, .py, .js, etc. | UTF-8 with chardet fallback |
| PDF | .pdf | pdfplumber |
| Word | .docx | python-docx |
| Excel | .xlsx | openpyxl |
| Unknown | * | Binary detection + chardet |

## API

### REST Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/search` | Start a new search |
| `GET` | `/api/search/{id}` | Get search status |
| `GET` | `/api/search/{id}/results` | Get search results |
| `DELETE` | `/api/search/{id}` | Cancel a search |
| `GET` | `/api/workers` | List all workers |
| `GET` | `/api/workers/{id}` | Get worker details |
| `GET` | `/api/preview?path=...&line=...` | Preview file contents |

### WebSocket Endpoints

| Path | Description |
|------|-------------|
| `/ws/worker?worker_id=...&hostname=...` | Worker connection |
| `/ws/dashboard` | Dashboard real-time feed |

## Testing

```bash
# Run integration tests (starts master + workers automatically)
cd tests
python test_integration.py
```

Tests cover:
- Basic search — verifies all expected matches are found with correct line numbers and context
- Cancellation — starts a search on a large dataset and cancels mid-flight
- Worker failure — kills a worker mid-search and verifies the surviving workers complete the job

## Key Design Decisions

- **One active search at a time** (v1) — simplifies coordination and resource management
- **In-memory state** — no database; all search state lives in the coordinator singleton
- **Random shuffle + round-robin** file partitioning for balanced load distribution
- **Heartbeat monitoring** (5s interval, 15s timeout) with automatic file reassignment on worker failure
- **Subprocess probe for python-magic** — avoids segfaults on Windows when libmagic DLLs are missing
