'use client';

import { useState, useEffect, useCallback } from 'react';
import { RefreshCw, ChevronDown, ChevronRight, ArrowUpDown } from 'lucide-react';
import { getHoldings, getExposure, getHedgingSuggestions, syncPortfolio } from '@/lib/api';
import type { PortfolioPosition, PortfolioExposure, HedgingSuggestion } from '@/lib/types';
import { DirectionPill } from '@/components/DirectionPill';
import { UrgencyBadge } from '@/components/UrgencyBadge';
import { ScoreBadge } from '@/components/ScoreBadge';
import { TimeAgo } from '@/components/TimeAgo';
import { LoadingSkeleton } from '@/components/LoadingSkeleton';

type SortKey = 'ticker' | 'value' | 'shares' | 'price';

export default function PortfolioPage() {
  const [holdings, setHoldings] = useState<PortfolioPosition[]>([]);
  const [exposure, setExposure] = useState<PortfolioExposure[]>([]);
  const [hedging, setHedging] = useState<HedgingSuggestion[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [syncMsg, setSyncMsg] = useState('');
  const [expanded, setExpanded] = useState<string | null>(null);
  const [sortKey, setSortKey] = useState<SortKey>('value');
  const [sortDesc, setSortDesc] = useState(true);

  const fetchAll = useCallback(async () => {
    try {
      const [h, e, hd] = await Promise.allSettled([
        getHoldings(),
        getExposure(),
        getHedgingSuggestions(),
      ]);
      if (h.status === 'fulfilled') setHoldings(h.value);
      if (e.status === 'fulfilled') setExposure(e.value);
      if (hd.status === 'fulfilled') setHedging(hd.value.suggestions);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchAll(); }, [fetchAll]);

  const handleSync = async () => {
    setSyncing(true);
    setSyncMsg('');
    try {
      const r = await syncPortfolio();
      setSyncMsg(`Synced ${r.positions_synced} positions — total value $${r.total_value.toLocaleString()}`);
      await fetchAll();
    } catch {
      setSyncMsg('Sync failed — check backend connection');
    } finally {
      setSyncing(false);
    }
  };

  const sorted = [...holdings].sort((a, b) => {
    let av = 0, bv = 0;
    if (sortKey === 'ticker') return sortDesc ? b.ticker.localeCompare(a.ticker) : a.ticker.localeCompare(b.ticker);
    if (sortKey === 'value') { av = a.total_value; bv = b.total_value; }
    if (sortKey === 'shares') { av = a.shares; bv = b.shares; }
    if (sortKey === 'price') { av = a.current_price ?? 0; bv = b.current_price ?? 0; }
    return sortDesc ? bv - av : av - bv;
  });

  const toggleSort = (k: SortKey) => {
    if (sortKey === k) setSortDesc(d => !d);
    else { setSortKey(k); setSortDesc(true); }
  };

  const exposureMap = Object.fromEntries(exposure.map(e => [e.ticker, e]));
  const totalValue = holdings.reduce((s, h) => s + h.total_value, 0);

  const SortTh = ({ k, label }: { k: SortKey; label: string }) => (
    <th
      className="px-3 py-2 text-left cursor-pointer select-none"
      onClick={() => toggleSort(k)}
      style={{ color: sortKey === k ? '#93c5fd' : '#475569' }}
    >
      <span className="flex items-center gap-1 text-xs font-medium uppercase tracking-wider">
        {label}
        <ArrowUpDown size={10} />
      </span>
    </th>
  );

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-bold" style={{ color: '#e2e8f0' }}>Portfolio</h1>
          <p className="text-xs" style={{ color: '#475569' }}>
            {holdings.length} positions · total value ${totalValue.toLocaleString(undefined, { maximumFractionDigits: 0 })}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {syncMsg && <span className="text-xs" style={{ color: '#22c55e' }}>{syncMsg}</span>}
          <button
            onClick={handleSync}
            disabled={syncing}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium"
            style={{ background: '#1e3a5f', color: '#60a5fa', border: '1px solid #1e3a5f' }}
          >
            <RefreshCw size={12} className={syncing ? 'animate-spin' : ''} />
            {syncing ? 'Syncing…' : 'Sync Portfolio'}
          </button>
        </div>
      </div>

      {/* Holdings table */}
      <div className="rounded-lg border overflow-hidden" style={{ background: '#0d1424', borderColor: '#1e2d42' }}>
        <div className="px-4 py-2.5" style={{ borderBottom: '1px solid #1e2d42' }}>
          <h2 className="text-sm font-semibold" style={{ color: '#e2e8f0' }}>Holdings</h2>
        </div>
        {loading ? (
          <div className="p-4"><LoadingSkeleton lines={6} height="h-6" /></div>
        ) : sorted.length === 0 ? (
          <div className="p-8 text-center">
            <p className="text-sm" style={{ color: '#475569' }}>No positions found. Click "Sync Portfolio" to load mock data.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr style={{ borderBottom: '1px solid #1e2d42' }}>
                  <SortTh k="ticker" label="Ticker" />
                  <SortTh k="shares" label="Shares" />
                  <SortTh k="price" label="Price" />
                  <SortTh k="value" label="Value" />
                  <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider" style={{ color: '#475569' }}>Avg Cost</th>
                  <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider" style={{ color: '#475569' }}>P&amp;L</th>
                  <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider" style={{ color: '#475569' }}>Sentiment</th>
                  <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider" style={{ color: '#475569' }}>Synced</th>
                </tr>
              </thead>
              <tbody>
                {sorted.map(pos => {
                  const exp = exposureMap[pos.ticker];
                  const pl = pos.current_price && pos.avg_cost_basis
                    ? (pos.current_price - pos.avg_cost_basis) * pos.shares
                    : null;
                  const plPct = pos.current_price && pos.avg_cost_basis
                    ? ((pos.current_price - pos.avg_cost_basis) / pos.avg_cost_basis) * 100
                    : null;
                  const isExpanded = expanded === pos.ticker;

                  return (
                    <>
                      <tr
                        key={pos.ticker}
                        className="cursor-pointer transition-colors"
                        style={{ borderBottom: '1px solid #1e2d42' }}
                        onClick={() => setExpanded(t => t === pos.ticker ? null : pos.ticker)}
                        onMouseEnter={e => (e.currentTarget.style.background = '#141d2e')}
                        onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
                      >
                        <td className="px-3 py-2.5">
                          <div className="flex items-center gap-1.5">
                            {isExpanded ? <ChevronDown size={12} style={{ color: '#64748b' }} /> : <ChevronRight size={12} style={{ color: '#64748b' }} />}
                            <span className="font-mono font-bold" style={{ color: '#60a5fa' }}>{pos.ticker}</span>
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono tabular-nums" style={{ color: '#94a3b8' }}>{pos.shares.toLocaleString()}</td>
                        <td className="px-3 py-2.5 font-mono tabular-nums" style={{ color: '#94a3b8' }}>${(pos.current_price ?? 0).toLocaleString()}</td>
                        <td className="px-3 py-2.5 font-mono tabular-nums font-medium" style={{ color: '#e2e8f0' }}>${pos.total_value.toLocaleString()}</td>
                        <td className="px-3 py-2.5 font-mono tabular-nums" style={{ color: '#64748b' }}>${pos.avg_cost_basis.toLocaleString()}</td>
                        <td className="px-3 py-2.5 font-mono tabular-nums">
                          {pl !== null ? (
                            <span style={{ color: pl >= 0 ? '#22c55e' : '#ef4444' }}>
                              {pl >= 0 ? '+' : ''}{pl.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                              <span className="text-[10px] ml-1">({plPct?.toFixed(1)}%)</span>
                            </span>
                          ) : '—'}
                        </td>
                        <td className="px-3 py-2.5">
                          {exp ? (
                            <div className="flex items-center gap-1.5">
                              <DirectionPill direction={exp.sentiment_direction} size="xs" />
                              <UrgencyBadge urgency={exp.urgency} size="xs" />
                            </div>
                          ) : <span style={{ color: '#475569' }}>—</span>}
                        </td>
                        <td className="px-3 py-2.5">
                          <TimeAgo timestamp={pos.synced_at} />
                        </td>
                      </tr>
                      {isExpanded && exp && (
                        <tr key={`${pos.ticker}-detail`} style={{ background: '#0d1424' }}>
                          <td colSpan={8} className="px-6 py-3">
                            <div className="grid grid-cols-4 gap-4">
                              <div>
                                <p className="text-[10px] uppercase tracking-wide mb-1" style={{ color: '#475569' }}>Avg Score (24h)</p>
                                <ScoreBadge score={exp.avg_sentiment_score} size="sm" />
                              </div>
                              <div>
                                <p className="text-[10px] uppercase tracking-wide mb-1" style={{ color: '#475569' }}>Signals</p>
                                <p className="text-sm font-mono" style={{ color: '#94a3b8' }}>{exp.signal_count}</p>
                              </div>
                              <div>
                                <p className="text-[10px] uppercase tracking-wide mb-1" style={{ color: '#475569' }}>Direction</p>
                                <DirectionPill direction={exp.sentiment_direction} />
                              </div>
                              <div>
                                <p className="text-[10px] uppercase tracking-wide mb-1" style={{ color: '#475569' }}>Urgency</p>
                                <UrgencyBadge urgency={exp.urgency} />
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Hedging suggestions */}
      {hedging.length > 0 && (
        <div className="rounded-lg border p-4" style={{ background: '#0d1424', borderColor: '#1e2d42' }}>
          <h2 className="text-sm font-semibold mb-3" style={{ color: '#e2e8f0' }}>Hedging Suggestions</h2>
          <div className="grid grid-cols-2 gap-3">
            {hedging.map((h, i) => (
              <div key={i} className="rounded-lg p-3" style={{ background: '#141d2e', border: '1px solid #1e2d42' }}>
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold" style={{ color: '#60a5fa' }}>{h.ticker}</span>
                    <span style={{ color: '#475569' }}>→</span>
                    <span className="font-mono font-bold" style={{ color: '#f59e0b' }}>{h.hedge_ticker}</span>
                  </div>
                  <UrgencyBadge urgency={h.urgency} size="xs" />
                </div>
                <p className="text-[10px] uppercase tracking-wide mb-1" style={{ color: '#475569' }}>
                  {h.hedge_type.replace('_', ' ')}
                </p>
                <p className="text-xs leading-4" style={{ color: '#94a3b8' }}>{h.rationale}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
