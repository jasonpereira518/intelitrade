'use client';

interface Props {
  urgency: string;
  size?: 'xs' | 'sm';
}

const STYLES: Record<string, string> = {
  critical: 'bg-red-500/20 text-red-300 border border-red-500/30',
  high: 'bg-orange-500/20 text-orange-300 border border-orange-500/30',
  moderate: 'bg-yellow-500/20 text-yellow-300 border border-yellow-500/30',
  low: 'bg-slate-500/15 text-slate-400 border border-slate-500/25',
};

export function UrgencyBadge({ urgency, size = 'sm' }: Props) {
  const style = STYLES[urgency.toLowerCase()] ?? STYLES.low;
  const sz = size === 'xs' ? 'px-1.5 py-0 text-[10px]' : 'px-2 py-0.5 text-xs';
  return (
    <span className={`rounded font-medium uppercase tracking-wide inline-block ${sz} ${style}`}>
      {urgency}
    </span>
  );
}
