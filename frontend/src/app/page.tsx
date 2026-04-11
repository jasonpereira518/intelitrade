'use client';

import { useState, useEffect, useCallback } from 'react';
import {
  PieChart, Pie, Cell, LineChart, Line, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, Legend,
} from 'recharts';
import { RefreshCw, TrendingUp, TrendingDown, AlertTriangle, Newspaper, MessageSquare } from 'lucide-react';
import { getImpactReport, getImpactAlerts, getArticles, getSocialSignals } from '@/lib/api';
import type { ImpactReport, PositionImpact, Article, SocialSignal, FeedItem } from '@/lib/types';
import { ScoreBadge } from '@/components/ScoreBadge';
import { DirectionPill } from '@/components/DirectionPill';
import { UrgencyBadge } from '@/components/UrgencyBadge';
import { ActionBadge } from '@/components/ActionBadge';
import { DataCard } from '@/components/DataCard';
import { TimeAgo } from '@/components/TimeAgo';
import { LoadingSkeleton } from '@/components/LoadingSkeleton';

const TICKER_COLORS = ['#3b82f6', '#22c55e', '#f59e0b', '#a855f7', '#ef4444'];

// ─── Helpers ──────────────────────────────────────────────────────────────────

function directionColor(d: string) {
  if (d === 'bullish') return '#22c55e';
  if (d === 'bearish') return '#ef4444';
  return '#64748b';
}

function buildFeedItems(articles: Article[], signals: SocialSignal[]): FeedItem[] {
  const a: FeedItem[] = articles.map(x => ({ kind: 'article' as const, ...x }));
  const s: FeedItem[] = signals.map(x => ({ kind: 'signal' as const, ...x }));
  return [...a, ...s].sort((x, y) => {
    const tx = x.kind === 'article' ? new Date(x.fetched_at).getTime() : new Date(x.fetched_at).getTime();
    const ty = y.kind === 'article' ? new Date(y.fetched_at).getTime() : new Date(y.fetched_at).getTime();
    return ty - tx;
  });
}

function buildTimelineData(articles: Article[], tickers: string[]) {
  const top5 = tickers.slice(0, 5);
  const now = Date.now();
  // Build hourly buckets for last 24h
  const buckets: Record<number, Record<string, number[]>> = {};
  for (let h = 23; h >= 0; h--) {
    buckets[h] = Object.fromEntries(top5.map(t => [t, []]));
  }
  articles.forEach(a => {
    if (!a.score) return;
    const hoursAgo = Math.floor((now - new Date(a.published_at).getTime()) / 3_600_000);
    if (hoursAgo < 0 || hoursAgo > 23) return;
    a.score.affected_tickers?.forEach(t => {
      if (top5.includes(t) && buckets[hoursAgo]) {
        buckets[hoursAgo][t].push(a.score!.score * 10);
      }
    });
  });
  return Array.from({ length: 24 }, (_, i) => {
    const h = 23 - i;
    const row: Record<string, number | string> = { hour: `${h}h` };
    top5.forEach(t => {
      const vals = buckets[h][t];
      if (vals.length > 0) row[t] = Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
    });
    return row;
  });
}

// ─── Sentiment heatmap row ────────────────────────────────────────────────────

function HeatmapRow({
  pos,
  articles,
  expanded,
  onToggle,
}: {
  pos: PositionImpact;
  articles: Article[];
  expanded: boolean;
  onToggle: () => void;
}) {
  const related = articles.filter(a =>
    a.score?.affected_tickers?.includes(pos.ticker)
  ).slice(0, 3);

  const impactSign = pos.estimated_impact_pct >= 0 ? '+' : '';
  const impactColor = pos.estimated_impact_pct < 0 ? '#ef4444' : pos.estimated_impact_pct > 0 ? '#22c55e' : '#64748b';

  return (
    <>
      <tr
        className="cursor-pointer transition-colors"
        style={{ borderBottom: '1px solid #1e2d42' }}
        onClick={onToggle}
        onMouseEnter={e => (e.currentTarget.style.background = '#141d2e')}
        onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
      >
        <td className="px-3 py-2.5">
          <span className="font-mono font-bold text-sm" style={{ color: '#60a5fa' }}>{pos.ticker}</span>
          <span className="ml-1.5 text-xs" style={{ color: '#475569' }}>{pos.sector}</span>
        </td>
        <td className="px-3 py-2.5 font-mono text-sm tabular-nums" style={{ color: '#94a3b8' }}>
          ${pos.value.toLocaleString()}
        </td>
        <td className="px-3 py-2.5">
          <ScoreBadge score={pos.avg_composite_score} />
        </td>
        <td className="px-3 py-2.5">
          <DirectionPill direction={pos.sentiment_direction} />
        </td>
        <td className="px-3 py-2.5 text-xs font-mono tabular-nums text-center" style={{ color: '#64748b' }}>
          {pos.signal_count}
        </td>
        <td className="px-3 py-2.5 font-mono text-xs tabular-nums">
          <span style={{ color: impactColor }}>
            {impactSign}{(pos.estimated_impact_pct * 100).toFixed(2)}%
          </span>
          <span className="block text-xs" style={{ color: impactColor }}>
            {impactSign}${Math.abs(pos.estimated_impact_usd).toLocaleString()}
          </span>
        </td>
        <td className="px-3 py-2.5">
          <ActionBadge action={pos.action} />
        </td>
      </tr>
      {expanded && (
        <tr style={{ background: '#0d1424' }}>
          <td colSpan={7} className="px-4 py-3">
            {related.length === 0 ? (
              <p className="text-xs" style={{ color: '#475569' }}>No recent headlines found for {pos.ticker}.</p>
            ) : (
              <div className="space-y-2">
                <p className="text-xs uppercase tracking-wide mb-2" style={{ color: '#475569' }}>Top headlines driving this signal</p>
                {related.map(a => (
                  <div key={a.article_id} className="flex items-start gap-3">
                    <span className="text-xs mt-0.5" style={{ color: a.score?.sentiment_direction === 'bearish' ? '#ef4444' : '#22c55e' }}>●</span>
                    <div>
                      <p className="text-xs" style={{ color: '#cbd5e1' }}>
                        {a.url ? <a href={a.url} target="_blank" rel="noopener noreferrer" className="hover:underline">{a.title}</a> : a.title}
                      </p>
                      <p className="text-[10px] mt-0.5" style={{ color: '#475569' }}>
                        {a.source} · <TimeAgo timestamp={a.published_at} />
                        {a.score && <> · score {a.score.score}/10</>}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function Dashboard() {
  const [report, setReport] = useState<ImpactReport | null>(null);
  const [alertCount, setAlertCount] = useState(0);
  const [articles, setArticles] = useState<Article[]>([]);
  const [signals, setSignals] = useState<SocialSignal[]>([]);
  const [loading, setLoading] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [expandedTicker, setExpandedTicker] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const fetchAll = useCallback(async () => {
    try {
      const [r, a, arts, sigs] = await Promise.allSettled([
        getImpactReport(),
        getImpactAlerts(),
        getArticles(30, 24),
        getSocialSignals(20),
      ]);
      if (r.status === 'fulfilled') setReport(r.value);
      if (a.status === 'fulfilled') setAlertCount(a.value.alert_count);
      if (arts.status === 'fulfilled') setArticles(arts.value);
      if (sigs.status === 'fulfilled') setSignals(sigs.value);
      setLastUpdated(new Date());
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    fetchAll();
    const id = setInterval(fetchAll, 60_000);
    return () => clearInterval(id);
  }, [fetchAll]);

  const handleRefresh = async () => {
    setRefreshing(true);
    await fetchAll();
  };

  // ── Derived data ────────────────────────────────────────────────────────────

  const sorted = report
    ? [...report.positions].sort((a, b) => Math.abs(b.estimated_impact_usd) - Math.abs(a.estimated_impact_usd))
    : [];

  const avgScore = report?.positions.length
    ? report.positions.reduce((s, p) => s + p.avg_composite_score, 0) / report.positions.length
    : 0;

  const pieData = report?.positions.map(p => ({
    name: p.ticker,
    value: p.value,
    color: directionColor(p.sentiment_direction),
  })) ?? [];

  const tickers = report?.positions.map(p => p.ticker) ?? [];
  const timelineData = buildTimelineData(articles, tickers);
  const feedItems = buildFeedItems(articles, signals);

  const totalImpact = report?.positions.reduce((s, p) => s + p.estimated_impact_usd, 0) ?? 0;

  // ── Render ──────────────────────────────────────────────────────────────────

  return (
    <div className="p-4 space-y-4" style={{ minHeight: '100%' }}>
      {/* Header row */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-bold" style={{ color: '#e2e8f0' }}>Dashboard</h1>
          <p className="text-xs" style={{ color: '#475569' }}>
            {lastUpdated ? `Last updated ${lastUpdated.toLocaleTimeString()}` : 'Loading…'}
          </p>
        </div>
        <button
          onClick={handleRefresh}
          disabled={refreshing}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium transition-colors"
          style={{ background: '#141d2e', color: '#64748b', border: '1px solid #1e2d42' }}
        >
          <RefreshCw size={12} className={refreshing ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {/* Top cards */}
      <div className="grid grid-cols-3 gap-3">
        {loading ? (
          <>
            {[0, 1, 2].map(i => (
              <div key={i} className="rounded-lg border p-4" style={{ background: '#141d2e', borderColor: '#1e2d42' }}>
                <LoadingSkeleton lines={2} />
              </div>
            ))}
          </>
        ) : (
          <>
            <DataCard
              title="Portfolio Value"
              value={`$${(report?.total_portfolio_value ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
              delta={
                <span style={{ color: totalImpact < 0 ? '#ef4444' : '#22c55e' }}>
                  {totalImpact >= 0 ? '+' : ''}{totalImpact.toLocaleString(undefined, { maximumFractionDigits: 0 })} est. impact
                </span>
              }
            />
            <DataCard
              title="Market Pulse"
              value={
                <span style={{ color: avgScore >= 70 ? '#ef4444' : avgScore >= 40 ? '#f59e0b' : '#22c55e' }}>
                  {avgScore.toFixed(0)}<span className="text-base text-slate-500">/100</span>
                </span>
              }
              subtitle={avgScore >= 70 ? 'High stress — monitor closely' : avgScore >= 40 ? 'Elevated — some risk' : 'Calm — low signal activity'}
            />
            <DataCard
              title="Active Alerts"
              value={
                <span style={{ color: alertCount > 0 ? '#ef4444' : '#22c55e' }}>
                  {alertCount}
                </span>
              }
              subtitle={alertCount > 0 ? 'Critical/high urgency positions' : 'No high-urgency signals'}
            />
          </>
        )}
      </div>

      {/* Middle section: heatmap + live feed */}
      <div className="grid gap-3" style={{ gridTemplateColumns: '3fr 2fr' }}>
        {/* Sentiment heatmap */}
        <div className="rounded-lg border overflow-hidden" style={{ background: '#0d1424', borderColor: '#1e2d42' }}>
          <div className="flex items-center justify-between px-4 py-2.5" style={{ borderBottom: '1px solid #1e2d42' }}>
            <h2 className="text-sm font-semibold" style={{ color: '#e2e8f0' }}>Sentiment Impact</h2>
            <span className="text-xs" style={{ color: '#475569' }}>
              {sorted.length} positions
            </span>
          </div>
          {loading ? (
            <div className="p-4"><LoadingSkeleton lines={5} height="h-6" /></div>
          ) : sorted.length === 0 ? (
            <div className="p-8 text-center">
              <p className="text-sm" style={{ color: '#475569' }}>No position data yet. Sync your portfolio first.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr style={{ borderBottom: '1px solid #1e2d42' }}>
                    {['Ticker', 'Value', 'Score', 'Direction', 'Signals', 'Est. Impact', 'Action'].map(h => (
                      <th key={h} className="px-3 py-2 text-left font-medium uppercase tracking-wider" style={{ color: '#475569' }}>
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {sorted.map(pos => (
                    <HeatmapRow
                      key={pos.ticker}
                      pos={pos}
                      articles={articles}
                      expanded={expandedTicker === pos.ticker}
                      onToggle={() => setExpandedTicker(t => t === pos.ticker ? null : pos.ticker)}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Live feed */}
        <div className="rounded-lg border flex flex-col overflow-hidden" style={{ background: '#0d1424', borderColor: '#1e2d42', maxHeight: 400 }}>
          <div className="flex items-center justify-between px-4 py-2.5 flex-shrink-0" style={{ borderBottom: '1px solid #1e2d42' }}>
            <h2 className="text-sm font-semibold" style={{ color: '#e2e8f0' }}>Live Feed</h2>
            <span className="flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full animate-pulse" style={{ background: '#22c55e' }} />
              <span className="text-xs" style={{ color: '#22c55e' }}>Live</span>
            </span>
          </div>
          <div className="overflow-y-auto flex-1">
            {loading ? (
              <div className="p-3 space-y-2">
                {[0,1,2,3].map(i => <div key={i} className="h-12 rounded animate-pulse" style={{ background: '#141d2e' }} />)}
              </div>
            ) : feedItems.length === 0 ? (
              <div className="p-6 text-center">
                <p className="text-xs" style={{ color: '#475569' }}>No recent news or signals. Trigger an ingestion to populate feed.</p>
              </div>
            ) : (
              <div className="divide-y" style={{ borderColor: '#1a2236' }}>
                {feedItems.slice(0, 30).map((item, i) => {
                  const isArticle = item.kind === 'article';
                  const score = isArticle ? (item.score?.score ?? 0) * 10 : (item.virality_score ?? 0) * 100;
                  const isHot = score > 70;
                  return (
                    <div
                      key={i}
                      className="px-3 py-2.5 flex gap-2"
                      style={{ borderLeft: isHot ? '2px solid #ef444440' : '2px solid transparent' }}
                    >
                      <div className="mt-0.5 flex-shrink-0">
                        {isArticle
                          ? <Newspaper size={12} style={{ color: '#3b82f6' }} />
                          : <MessageSquare size={12} style={{ color: '#a855f7' }} />
                        }
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-xs leading-4 truncate" style={{ color: '#cbd5e1' }}>
                          {isArticle ? item.title : item.content}
                        </p>
                        <div className="flex items-center gap-2 mt-0.5">
                          <span className="text-[10px]" style={{ color: '#475569' }}>
                            {isArticle ? item.source.replace('rss:', '').replace('newsapi:', '') : `@${item.author_handle}`}
                          </span>
                          <TimeAgo timestamp={isArticle ? item.published_at : item.fetched_at} />
                          {score > 0 && (
                            <span
                              className="text-[10px] font-mono"
                              style={{ color: score >= 70 ? '#ef4444' : score >= 40 ? '#f59e0b' : '#22c55e' }}
                            >
                              {score.toFixed(0)}
                            </span>
                          )}
                          {isArticle && item.score?.affected_tickers?.slice(0, 2).map(t => (
                            <span key={t} className="text-[10px] font-mono px-1 rounded" style={{ background: '#1e3a5f', color: '#93c5fd' }}>
                              {t}
                            </span>
                          ))}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Bottom section: pie + timeline */}
      <div className="grid grid-cols-2 gap-3">
        {/* Allocation pie */}
        <div className="rounded-lg border p-4" style={{ background: '#0d1424', borderColor: '#1e2d42' }}>
          <h2 className="text-sm font-semibold mb-3" style={{ color: '#e2e8f0' }}>Portfolio Allocation</h2>
          {pieData.length === 0 ? (
            <div className="h-40 flex items-center justify-center">
              <p className="text-xs" style={{ color: '#475569' }}>No data</p>
            </div>
          ) : (
            <div className="flex items-center gap-4">
              <ResponsiveContainer width={160} height={160}>
                <PieChart>
                  <Pie data={pieData} cx="50%" cy="50%" innerRadius={40} outerRadius={70} dataKey="value" strokeWidth={0}>
                    {pieData.map((entry, i) => (
                      <Cell key={i} fill={entry.color} opacity={0.85} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ background: '#141d2e', border: '1px solid #1e2d42', borderRadius: 6, fontSize: 11 }}
                    formatter={(v) => [`$${Number(v).toLocaleString()}`, '']}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="flex flex-col gap-1.5 flex-1">
                {pieData.slice(0, 8).map((d, i) => (
                  <div key={i} className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <div className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: d.color }} />
                      <span className="text-xs font-mono" style={{ color: '#94a3b8' }}>{d.name}</span>
                    </div>
                    <span className="text-xs font-mono tabular-nums" style={{ color: '#64748b' }}>
                      {((d.value / (report?.total_portfolio_value ?? 1)) * 100).toFixed(1)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Score timeline */}
        <div className="rounded-lg border p-4" style={{ background: '#0d1424', borderColor: '#1e2d42' }}>
          <h2 className="text-sm font-semibold mb-3" style={{ color: '#e2e8f0' }}>Score Timeline (24h)</h2>
          {tickers.length === 0 ? (
            <div className="h-40 flex items-center justify-center">
              <p className="text-xs" style={{ color: '#475569' }}>No data</p>
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={160}>
              <LineChart data={timelineData} margin={{ top: 0, right: 0, bottom: 0, left: -20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e2d42" />
                <XAxis dataKey="hour" tick={{ fontSize: 10, fill: '#475569' }} interval={5} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: '#475569' }} />
                <Tooltip
                  contentStyle={{ background: '#141d2e', border: '1px solid #1e2d42', borderRadius: 6, fontSize: 11 }}
                />
                <Legend wrapperStyle={{ fontSize: 10, color: '#64748b' }} />
                {tickers.slice(0, 5).map((t, i) => (
                  <Line
                    key={t}
                    type="monotone"
                    dataKey={t}
                    stroke={TICKER_COLORS[i % TICKER_COLORS.length]}
                    strokeWidth={1.5}
                    dot={false}
                    connectNulls={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </div>
  );
}
