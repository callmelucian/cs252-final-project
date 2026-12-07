export function IndexingProgressBar({ percent, label }: { percent: number; label: string }) {
  return (
    <div className="indexing-progress-bar" role="progressbar" aria-label={label}
      aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
      <div className="indexing-progress-fill" style={{ width: `${percent}%` }} />
    </div>
  );
}
