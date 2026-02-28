import { useEffect, useRef, useCallback, useState } from "react";

export type WsMessage =
  | {
      type: "search_started";
      search_id: string;
      total_files: number;
      worker_count: number;
    }
  | {
      type: "result";
      search_id: string;
      file_path: string;
      file_name: string;
      line_number: number;
      match_text: string;
      context_before: string[];
      context_after: string[];
      worker_id: string;
    }
  | {
      type: "progress";
      search_id: string;
      files_searched: number;
      total_files: number;
      results_found: number;
    }
  | {
      type: "worker_failed";
      worker_id: string;
      reassigned_files: number;
    }
  | {
      type: "search_complete";
      search_id: string;
      total_results: number;
      duration_ms: number;
    };

type Listener = (msg: WsMessage) => void;

export function useWebSocket(url: string) {
  const wsRef = useRef<WebSocket | null>(null);
  const listenersRef = useRef<Set<Listener>>(new Set());
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let reconnectTimer: ReturnType<typeof setTimeout>;
    let delay = 1000;

    function connect() {
      if (cancelled) return;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        setConnected(true);
        delay = 1000;
      };

      ws.onmessage = (event) => {
        try {
          const msg: WsMessage = JSON.parse(event.data);
          listenersRef.current.forEach((fn) => fn(msg));
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        setConnected(false);
        wsRef.current = null;
        if (!cancelled) {
          reconnectTimer = setTimeout(connect, delay);
          delay = Math.min(delay * 2, 30000);
        }
      };

      ws.onerror = () => {
        ws.close();
      };
    }

    connect();

    return () => {
      cancelled = true;
      clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, [url]);

  const subscribe = useCallback((fn: Listener) => {
    listenersRef.current.add(fn);
    return () => {
      listenersRef.current.delete(fn);
    };
  }, []);

  return { connected, subscribe };
}
