import { useCallback, useEffect, useState } from "react";

const API_BASE = "http://localhost:8000";
const POLL_INTERVAL = 5000;

interface Worker {
  worker_id: string;
  hostname: string;
  status: "idle" | "searching" | "connected" | "dead";
  current_search_id: string | null;
  files_processed: number;
  files_assigned: number;
  last_heartbeat: string | null;
}

const STATUS_STYLES: Record<string, string> = {
  idle: "bg-gray-700 text-gray-300",
  searching: "bg-blue-600/20 text-blue-400",
  connected: "bg-green-600/20 text-green-400",
  dead: "bg-red-600/20 text-red-400",
};

function formatHeartbeat(iso: string | null): string {
  if (!iso) return "never";
  const dt = new Date(iso);
  const ago = Math.round((Date.now() - dt.getTime()) / 1000);
  if (ago < 5) return "just now";
  if (ago < 60) return `${ago}s ago`;
  if (ago < 3600) return `${Math.floor(ago / 60)}m ago`;
  return dt.toLocaleTimeString();
}

export default function WorkersPage() {
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [error, setError] = useState<string | null>(null);

  const fetchWorkers = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/workers`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setWorkers(await res.json());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to fetch workers");
    }
  }, []);

  useEffect(() => {
    fetchWorkers();
    const id = setInterval(fetchWorkers, POLL_INTERVAL);
    return () => clearInterval(id);
  }, [fetchWorkers]);

  const masterHost = window.location.hostname || "localhost";

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Workers</h2>
        <span className="text-sm text-gray-500">
          Auto-refreshes every 5s
        </span>
      </div>

      {error && (
        <div className="rounded-lg border border-red-800 bg-red-900/30 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {workers.length === 0 && !error ? (
        <p className="py-8 text-center text-sm text-gray-500">
          No workers connected.
        </p>
      ) : (
        <div className="overflow-hidden rounded-lg border border-gray-800">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-gray-800 bg-gray-900/50 text-xs uppercase text-gray-400">
              <tr>
                <th className="px-4 py-3">Worker</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Files</th>
                <th className="px-4 py-3">Task</th>
                <th className="px-4 py-3">Last heartbeat</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {workers.map((w) => (
                <tr key={w.worker_id} className="hover:bg-gray-900/40">
                  <td className="px-4 py-3">
                    <div className="font-medium text-gray-100">{w.hostname}</div>
                    <div className="font-mono text-xs text-gray-500">
                      {w.worker_id}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLES[w.status] ?? STATUS_STYLES.idle}`}
                    >
                      {w.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-gray-300">
                    {w.files_processed} / {w.files_assigned}
                  </td>
                  <td className="px-4 py-3">
                    {w.current_search_id ? (
                      <span className="font-mono text-xs text-blue-400">
                        {w.current_search_id.slice(0, 8)}...
                      </span>
                    ) : (
                      <span className="text-xs text-gray-600">&mdash;</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-gray-400">
                    {formatHeartbeat(w.last_heartbeat)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="rounded-lg border border-gray-800 bg-gray-900/50 p-5">
        <h3 className="mb-2 text-sm font-semibold text-gray-300">
          How to add a worker
        </h3>
        <p className="mb-3 text-sm text-gray-400">
          Run the following command on any machine that can reach this server:
        </p>
        <pre className="overflow-x-auto rounded-lg bg-gray-950 px-4 py-3 font-mono text-sm text-green-400">
          python -m agent.main --master ws://{masterHost}:8000
        </pre>
      </div>
    </div>
  );
}
