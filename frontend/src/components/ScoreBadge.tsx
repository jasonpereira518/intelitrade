'use client';

interface Props {
  score: number;
  showBar?: boolean;
  size?: 'sm' | 'md';
}

export function ScoreBadge({ score, showBar = true, size = 'md' }: Props) {
  const clamped = Math.max(0, Math.min(100, score));
  const color =
    clamped >= 70
      ? '#ef4444'
      : clamped >= 40
      ? '#f59e0b'
      : '#22c55e';

  return (
    <div className="flex items-center gap-2">
      <span
        className={`font-mono font-bold tabular-nums ${size === 'sm' ? 'text-xs' : 'text-sm'}`}
        style={{ color }}
      >
        {clamped.toFixed(0)}
      </span>
      {showBar && (
        <div className="w-14 h-1.5 rounded-full overflow-hidden" style={{ background: '#243041' }}>
          <div
            className="h-full rounded-full transition-all duration-300"
            style={{ width: `${clamped}%`, background: color }}
          />
        </div>
      )}
    </div>
  );
}
