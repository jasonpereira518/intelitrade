'use client';

import { useEffect, useState } from 'react';

function timeAgo(date: Date): string {
  const secs = Math.floor((Date.now() - date.getTime()) / 1000);
  if (secs < 60) return `${secs}s ago`;
  const mins = Math.floor(secs / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

interface Props {
  timestamp: string;
  className?: string;
}

export function TimeAgo({ timestamp, className = '' }: Props) {
  const [label, setLabel] = useState(() => timeAgo(new Date(timestamp)));

  useEffect(() => {
    const id = setInterval(() => setLabel(timeAgo(new Date(timestamp))), 30_000);
    return () => clearInterval(id);
  }, [timestamp]);

  return (
    <span className={`text-xs tabular-nums ${className}`} style={{ color: '#64748b' }}>
      {label}
    </span>
  );
}
