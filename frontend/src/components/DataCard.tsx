'use client';

import { ReactNode } from 'react';

interface Props {
  title: string;
  value: ReactNode;
  delta?: ReactNode;
  subtitle?: string;
  onClick?: () => void;
  className?: string;
}

export function DataCard({ title, value, delta, subtitle, onClick, className = '' }: Props) {
  return (
    <div
      className={`rounded-lg border p-4 flex flex-col gap-1 ${onClick ? 'cursor-pointer hover:border-blue-500/40 transition-colors' : ''} ${className}`}
      style={{ background: '#141d2e', borderColor: '#1e2d42' }}
      onClick={onClick}
    >
      <p className="text-xs font-medium uppercase tracking-wider" style={{ color: '#64748b' }}>
        {title}
      </p>
      <div className="text-2xl font-bold font-mono tabular-nums" style={{ color: '#e2e8f0' }}>
        {value}
      </div>
      {delta && <div className="text-sm font-mono">{delta}</div>}
      {subtitle && <p className="text-xs mt-1" style={{ color: '#64748b' }}>{subtitle}</p>}
    </div>
  );
}
