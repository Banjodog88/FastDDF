interface Props {
  filesSearched: number;
  totalFiles: number;
  resultsFound: number;
}

export default function ProgressBar({
  filesSearched,
  totalFiles,
  resultsFound,
}: Props) {
  const pct = totalFiles > 0 ? (filesSearched / totalFiles) * 100 : 0;

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-sm">
        <span className="text-gray-300">
          Found <span className="font-semibold text-white">{resultsFound}</span>{" "}
          results &mdash;{" "}
          <span className="font-semibold text-white">{filesSearched}</span> of{" "}
          <span className="font-semibold text-white">{totalFiles}</span> files
          searched
        </span>
        <span className="font-mono text-gray-400">{pct.toFixed(0)}%</span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-gray-800">
        <div
          className="h-full rounded-full bg-blue-500 transition-all duration-300"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
