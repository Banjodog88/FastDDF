import { useState } from "react";

interface Props {
  filePath: string;
  fileName: string;
  lineNumber: number;
  matchText: string;
  contextBefore: string[];
  contextAfter: string[];
  query: string;
  isRegex: boolean;
}

function highlightMatch(text: string, query: string, isRegex: boolean) {
  if (!query) return text;

  try {
    const pattern = isRegex ? new RegExp(query, "gi") : null;
    const parts: { text: string; highlight: boolean }[] = [];

    if (pattern) {
      let lastIndex = 0;
      let match: RegExpExecArray | null;
      while ((match = pattern.exec(text)) !== null) {
        if (match.index > lastIndex) {
          parts.push({ text: text.slice(lastIndex, match.index), highlight: false });
        }
        parts.push({ text: match[0], highlight: true });
        lastIndex = match.index + match[0].length;
        if (match[0].length === 0) break;
      }
      if (lastIndex < text.length) {
        parts.push({ text: text.slice(lastIndex), highlight: false });
      }
    } else {
      const lower = text.toLowerCase();
      const qLower = query.toLowerCase();
      let start = 0;
      let idx: number;
      while ((idx = lower.indexOf(qLower, start)) !== -1) {
        if (idx > start) {
          parts.push({ text: text.slice(start, idx), highlight: false });
        }
        parts.push({ text: text.slice(idx, idx + query.length), highlight: true });
        start = idx + query.length;
      }
      if (start < text.length) {
        parts.push({ text: text.slice(start), highlight: false });
      }
    }

    if (parts.length === 0) return text;

    return parts.map((p, i) =>
      p.highlight ? (
        <mark key={i} className="rounded bg-yellow-400/30 px-0.5 text-yellow-200">
          {p.text}
        </mark>
      ) : (
        <span key={i}>{p.text}</span>
      )
    );
  } catch {
    return text;
  }
}

export default function ResultCard({
  filePath,
  fileName,
  lineNumber,
  matchText,
  contextBefore,
  contextAfter,
  query,
  isRegex,
}: Props) {
  const [copied, setCopied] = useState(false);

  function copyPath() {
    navigator.clipboard.writeText(filePath).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  }

  const fileUrl = `file:///${filePath.replace(/\\/g, "/")}`;
  const startLine = lineNumber - contextBefore.length;

  return (
    <div className="rounded-lg border border-gray-800 bg-gray-900">
      <div className="flex items-center gap-3 border-b border-gray-800 px-4 py-2">
        <span className="rounded bg-blue-600/20 px-2 py-0.5 font-mono text-xs font-semibold text-blue-400">
          L{lineNumber}
        </span>
        <a
          href={fileUrl}
          className="min-w-0 flex-1 truncate text-sm text-blue-400 hover:text-blue-300 hover:underline"
          title={filePath}
        >
          {fileName}
          <span className="ml-1 text-gray-500">
            {filePath.replace(fileName, "")}
          </span>
        </a>
        <button
          onClick={copyPath}
          className="shrink-0 rounded px-2 py-1 text-xs text-gray-400 transition hover:bg-gray-800 hover:text-gray-200"
          title="Copy file path"
        >
          {copied ? "Copied!" : "Copy path"}
        </button>
      </div>

      <pre className="overflow-x-auto px-4 py-3 font-mono text-xs leading-5">
        {contextBefore.map((line, i) => (
          <div key={`b${i}`} className="text-gray-500">
            <span className="mr-3 inline-block w-8 text-right text-gray-600">
              {startLine + i}
            </span>
            {line}
          </div>
        ))}
        <div className="rounded bg-gray-800/60 text-gray-100">
          <span className="mr-3 inline-block w-8 text-right text-yellow-500">
            {lineNumber}
          </span>
          {highlightMatch(matchText, query, isRegex)}
        </div>
        {contextAfter.map((line, i) => (
          <div key={`a${i}`} className="text-gray-500">
            <span className="mr-3 inline-block w-8 text-right text-gray-600">
              {lineNumber + 1 + i}
            </span>
            {line}
          </div>
        ))}
      </pre>
    </div>
  );
}
