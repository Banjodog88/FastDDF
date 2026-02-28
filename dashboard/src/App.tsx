import { useState } from "react";
import SearchPage from "./pages/SearchPage";
import WorkersPage from "./pages/WorkersPage";

type Page = "search" | "workers";

export default function App() {
  const [page, setPage] = useState<Page>("search");

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      <header className="border-b border-gray-800 px-6 py-4">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <h1 className="text-xl font-bold tracking-tight">Fast DDF</h1>
          <nav className="flex gap-1">
            <button
              onClick={() => setPage("search")}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                page === "search"
                  ? "bg-gray-800 text-white"
                  : "text-gray-400 hover:bg-gray-800/50 hover:text-gray-200"
              }`}
            >
              Search
            </button>
            <button
              onClick={() => setPage("workers")}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                page === "workers"
                  ? "bg-gray-800 text-white"
                  : "text-gray-400 hover:bg-gray-800/50 hover:text-gray-200"
              }`}
            >
              Workers
            </button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-6">
        {page === "search" && <SearchPage />}
        {page === "workers" && <WorkersPage />}
      </main>
    </div>
  );
}
