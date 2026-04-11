'use client';

interface Props {
  lines?: number;
  height?: string;
  className?: string;
}

export function LoadingSkeleton({ lines = 3, height = 'h-4', className = '' }: Props) {
  return (
    <div className={`space-y-2 ${className}`}>
      {Array.from({ length: lines }).map((_, i) => (
        <div
          key={i}
          className={`animate-pulse rounded ${height}`}
          style={{
            background: '#1e2d42',
            width: i === lines - 1 ? '60%' : '100%',
          }}
        />
      ))}
    </div>
  );
}

export function SkeletonCard({ className = '' }: { className?: string }) {
  return (
    <div
      className={`rounded-lg border p-4 ${className}`}
      style={{ background: '#141d2e', borderColor: '#1e2d42' }}
    >
      <LoadingSkeleton lines={3} />
    </div>
  );
}
