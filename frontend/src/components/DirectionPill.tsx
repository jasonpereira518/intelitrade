'use client';

interface Props {
  direction: string;
  size?: 'xs' | 'sm';
}

const STYLES: Record<string, string> = {
  bullish: 'bg-green-500/15 text-green-400 border border-green-500/25',
  bearish: 'bg-red-500/15 text-red-400 border border-red-500/25',
  neutral: 'bg-slate-500/15 text-slate-400 border border-slate-500/25',
};

export function DirectionPill({ direction, size = 'sm' }: Props) {
  const style = STYLES[direction.toLowerCase()] ?? STYLES.neutral;
  const sz = size === 'xs' ? 'px-1.5 py-0 text-[10px]' : 'px-2 py-0.5 text-xs';
  return (
    <span className={`rounded-full font-medium inline-block ${sz} ${style}`}>
      {direction}
    </span>
  );
}
