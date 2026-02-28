import { useState } from "react";

export interface SearchParams {
  path: string;
  query: string;
  mode: "exact" | "regex";
  case_sensitive: boolean;
  include_filenames: boolean;
  file_extensions: string[] | null;
}

interface Props {
  onSearch: (params: SearchParams) => void;
  disabled: boolean;
}

export default function SearchForm({ onSearch, disabled }: Props) {
  const [path, setPath] = useState("");
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"exact" | "regex">("exact");
  const [caseSensitive, setCaseSensitive] = useState(false);
  const [includeFilenames, setIncludeFilenames] = useState(false);
  const [extensions, setExtensions] = useState("");
  const [allTypes, setAllTypes] = useState(true);

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!path.trim() || !query.trim()) return;

    let fileExtensions: string[] | null = null;
    if (!allTypes) {
      const exts = extensions
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
        .map((s) => (s.startsWith(".") ? s : `.${s}`));
      fileExtensions = exts.length > 0 ? exts : null;
    }

    onSearch({
      path: path.trim(),
      query: query.trim(),
      mode,
      case_sensitive: caseSensitive,
      include_filenames: includeFilenames,
      file_extensions: fileExtensions,
    });
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-sm font-medium text-gray-400">
            Directory path
          </label>
          <input
            type="text"
            value={path}
            onChange={(e) => setPath(e.target.value)}
            placeholder="/path/to/search"
            className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-gray-100 placeholder-gray-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium text-gray-400">
            Search query
          </label>
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="search term or /regex/"
            className="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-gray-100 placeholder-gray-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-4">
        <label className="flex cursor-pointer items-center gap-2 text-sm text-gray-300">
          <input
            type="checkbox"
            checked={mode === "regex"}
            onChange={(e) => setMode(e.target.checked ? "regex" : "exact")}
            className="rounded border-gray-600 bg-gray-800 text-blue-500 focus:ring-blue-500"
          />
          Regex
        </label>

        <label className="flex cursor-pointer items-center gap-2 text-sm text-gray-300">
          <input
            type="checkbox"
            checked={caseSensitive}
            onChange={(e) => setCaseSensitive(e.target.checked)}
            className="rounded border-gray-600 bg-gray-800 text-blue-500 focus:ring-blue-500"
          />
          Case sensitive
        </label>

        <label className="flex cursor-pointer items-center gap-2 text-sm text-gray-300">
          <input
            type="checkbox"
            checked={includeFilenames}
            onChange={(e) => setIncludeFilenames(e.target.checked)}
            className="rounded border-gray-600 bg-gray-800 text-blue-500 focus:ring-blue-500"
          />
          Include filenames
        </label>

        <label className="flex cursor-pointer items-center gap-2 text-sm text-gray-300">
          <input
            type="checkbox"
            checked={allTypes}
            onChange={(e) => setAllTypes(e.target.checked)}
            className="rounded border-gray-600 bg-gray-800 text-blue-500 focus:ring-blue-500"
          />
          All document types
        </label>

        {!allTypes && (
          <div className="flex items-center gap-2">
            <label className="text-sm text-gray-400">Extensions:</label>
            <input
              type="text"
              value={extensions}
              onChange={(e) => setExtensions(e.target.value)}
              placeholder=".py, .js, .txt"
              className="w-40 rounded-lg border border-gray-700 bg-gray-900 px-2 py-1 text-sm text-gray-100 placeholder-gray-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>
        )}
      </div>

      <button
        type="submit"
        disabled={disabled || !path.trim() || !query.trim()}
        className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-40"
      >
        Search
      </button>
    </form>
  );
}
