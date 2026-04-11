'use client';

interface Props {
  action: string;
}

const STYLES: Record<string, string> = {
  reduce: 'bg-red-500/20 text-red-300 border border-red-500/30',
  hedge: 'bg-orange-500/20 text-orange-300 border border-orange-500/30',
  accumulate: 'bg-green-500/20 text-green-300 border border-green-500/30',
  watch: 'bg-blue-500/20 text-blue-300 border border-blue-500/30',
  hold: 'bg-slate-500/15 text-slate-400 border border-slate-500/25',
};

export function ActionBadge({ action }: Props) {
  const style = STYLES[action.toLowerCase()] ?? STYLES.hold;
  return (
    <span className={`px-2 py-0.5 rounded text-xs font-medium uppercase tracking-wide border ${style}`}>
      {action}
    </span>
  );
}
