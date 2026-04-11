'use client';

interface Props {
  live?: boolean;
}

export function LiveIndicator({ live = true }: Props) {
  return (
    <div className="flex items-center gap-1.5">
      <span className="relative flex h-2 w-2">
        {live && (
          <span
            className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75"
            style={{ background: '#22c55e' }}
          />
        )}
        <span
          className="relative inline-flex rounded-full h-2 w-2"
          style={{ background: live ? '#22c55e' : '#64748b' }}
        />
      </span>
      <span className="text-xs" style={{ color: live ? '#22c55e' : '#64748b' }}>
        {live ? 'Live' : 'Offline'}
      </span>
    </div>
  );
}
