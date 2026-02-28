import { useCallback, useEffect, useRef, useState } from "react";
import SearchForm, { SearchParams } from "../components/SearchForm";
import ProgressBar from "../components/ProgressBar";
import ResultCard from "../components/ResultCard";
import { useWebSocket, WsMessage } from "../hooks/useWebSocket";

const API_BASE = "http://localhost:8000";
const WS_URL = "ws://localhost:8000/ws/dashboard";

interface SearchResult {
  file_path: string;
  file_name: string;
  line_number: number;
  match_text: string;
  context_before: string[];
  context_after: string[];
  worker_id: string;
}

type Status = "idle" | "crawling" | "searching" | "completed" | "cancelled" | "failed";

export default function SearchPage() {
  const [searchId, setSearchId] = useState<string | null>(null);
  const [status, setStatus] = useState<Status>("idle");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [totalFiles, setTotalFiles] = useState(0);
  const [filesSearched, setFilesSearched] = useState(0);
  const [durationMs, setDurationMs] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchMode, setSearchMode] = useState<"exact" | "regex">("exact");

  const searchIdRef = useRef<string | null>(null);
  const { connected, subscribe } = useWebSocket(WS_URL);

  const handleMessage = useCallback((msg: WsMessage) => {
    if ("search_id" in msg && msg.search_id !== searchIdRef.current) return;

    switch (msg.type) {
      case "search_started":
        setTotalFiles(msg.total_files);
        setStatus("searching");
        break;

      case "result":
        setResults((prev) => [
          ...prev,
          {
            file_path: msg.file_path,
            file_name: msg.file_name,
            line_number: msg.line_number,
            match_text: msg.match_text,
            context_before: msg.context_before,
            context_after: msg.context_after,
            worker_id: msg.worker_id,
          },
        ]);
        break;

      case "progress":
        setFilesSearched(msg.files_searched);
        setTotalFiles(msg.total_files);
        break;

      case "search_complete":
        setStatus("completed");
        setDurationMs(msg.duration_ms);
        // Ensure progress shows 100% on completion
        setTotalFiles((total) => {
          setFilesSearched(total);
          return total;
        });
        break;

      case "worker_failed":
        // Workers can fail mid-search; coordinator handles reassignment.
        break;
    }
  }, []);

  useEffect(() => {
    return subscribe(handleMessage);
  }, [subscribe, handleMessage]);

  async function handleSearch(params: SearchParams) {
    setError(null);
    setResults([]);
    setFilesSearched(0);
    setTotalFiles(0);
    setDurationMs(null);
    setStatus("crawling");
    setSearchQuery(params.query);
    setSearchMode(params.mode);

    try {
      const res = await fetch(`${API_BASE}/api/search`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
      });

      if (!res.ok) {
        const body = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(body.detail || `HTTP ${res.status}`);
      }

      const data = await res.json();
      setSearchId(data.search_id);
      searchIdRef.current = data.search_id;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Search request failed");
      setStatus("idle");
    }
  }

  async function handleCancel() {
    if (!searchId) return;
    try {
      await fetch(`${API_BASE}/api/search/${searchId}`, { method: "DELETE" });
    } catch {
      // best-effort
    }
    setStatus("cancelled");
  }

  const isActive = status === "crawling" || status === "searching";

  return (
    <div className="space-y-6">
      <SearchForm onSearch={handleSearch} disabled={isActive} />

      {error && (
        <div className="rounded-lg border border-red-800 bg-red-900/30 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {status !== "idle" && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              {isActive && (
                <div className="h-2 w-2 animate-pulse rounded-full bg-blue-500" />
              )}
              <span className="text-sm text-gray-400">
                {status === "crawling" && "Crawling directory..."}
                {status === "searching" && "Searching files..."}
                {status === "completed" &&
                  `Completed${durationMs != null ? ` in ${(durationMs / 1000).toFixed(1)}s` : ""}`}
                {status === "cancelled" && "Cancelled"}
                {status === "failed" && "Failed"}
              </span>
              {!connected && (
                <span className="text-xs text-yellow-500">
                  (dashboard disconnected)
                </span>
              )}
            </div>
            {isActive && (
              <button
                onClick={handleCancel}
                className="rounded-lg border border-red-700 px-4 py-1.5 text-sm text-red-400 transition hover:bg-red-900/40"
              >
                Stop
              </button>
            )}
          </div>

          {totalFiles > 0 && (
            <ProgressBar
              filesSearched={filesSearched}
              totalFiles={totalFiles}
              resultsFound={results.length}
            />
          )}

          {results.length > 0 && (
            <div className="space-y-3">
              {results.map((r, i) => (
                <ResultCard
                  key={`${r.file_path}:${r.line_number}:${i}`}
                  filePath={r.file_path}
                  fileName={r.file_name}
                  lineNumber={r.line_number}
                  matchText={r.match_text}
                  contextBefore={r.context_before}
                  contextAfter={r.context_after}
                  query={searchQuery}
                  isRegex={searchMode === "regex"}
                />
              ))}
            </div>
          )}

          {status !== "crawling" && results.length === 0 && !isActive && (
            <p className="py-8 text-center text-sm text-gray-500">
              No results found.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
