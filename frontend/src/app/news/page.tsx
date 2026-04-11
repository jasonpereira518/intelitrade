'use client';

import { useState, useEffect, useCallback } from 'react';
import { RefreshCw, ExternalLink, X, Filter } from 'lucide-react';
import { getArticles, triggerIngest } from '@/lib/api';
import type { Article } from '@/lib/types';
import { ScoreBadge } from '@/components/ScoreBadge';
import { DirectionPill } from '@/components/DirectionPill';
import { TimeAgo } from '@/components/TimeAgo';
import { LoadingSkeleton } from '@/components/LoadingSkeleton';

const DIRECTIONS = ['all', 'bullish', 'bearish', 'neutral'];

export default function NewsPage() {
  const [articles, setArticles] = useState<Article[]>([]);
  const [loading, setLoading] = useState(true);
  const [ingesting, setIngesting] = useState(false);
  const [ingestMsg, setIngestMsg] = useState('');
  const [selectedArticle, setSelectedArticle] = useState<Article | null>(null);
  const [minScore, setMinScore] = useState(0);
  const [direction, setDirection] = useState('all');
  const [sourceFilter, setSourceFilter] = useState('');

  const fetchArticles = useCallback(async () => {
    try {
      const data = await getArticles(50, 48);
      setArticles(data);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchArticles(); }, [fetchArticles]);

  const handleIngest = async () => {
    setIngesting(true);
    setIngestMsg('');
    try {
      const r = await triggerIngest() as Record<string, number>;
      setIngestMsg(`Fetched ${r.total_fetched ?? 0}, scored ${r.scored ?? 0} articles`);
      await fetchArticles();
    } catch {
      setIngestMsg('Ingestion failed');
    } finally {
      setIngesting(false);
    }
  };

  const filtered = articles.filter(a => {
    if (minScore > 0 && (a.score?.score ?? 0) * 10 < minScore) return false;
    if (direction !== 'all' && a.score?.sentiment_direction !== direction) return false;
    if (sourceFilter && !a.source.toLowerCase().includes(sourceFilter.toLowerCase())) return false;
    return true;
  });

  const sources = [...new Set(articles.map(a => a.source.split(':')[0]))];

  return (
    <div className="p-4 h-full flex flex-col">
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div>
          <h1 className="text-lg font-bold" style={{ color: '#e2e8f0' }}>News Feed</h1>
          <p className="text-xs" style={{ color: '#475569' }}>
            {filtered.length} of {articles.length} articles
          </p>
        </div>
        <div className="flex items-center gap-2">
          {ingestMsg && <span className="text-xs" style={{ color: '#22c55e' }}>{ingestMsg}</span>}
          <button
            onClick={handleIngest}
            disabled={ingesting}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium"
            style={{ background: '#1e3a5f', color: '#60a5fa', border: '1px solid #1e3a5f' }}
          >
            <RefreshCw size={12} className={ingesting ? 'animate-spin' : ''} />
            {ingesting ? 'Ingesting…' : 'Refresh News'}
          </button>
        </div>
      </div>

      {/* Filter bar */}
      <div
        className="flex items-center gap-3 px-3 py-2 rounded-lg mb-4 flex-shrink-0"
        style={{ background: '#0d1424', border: '1px solid #1e2d42' }}
      >
        <Filter size={12} style={{ color: '#475569' }} />

        <select
          value={sourceFilter}
          onChange={e => setSourceFilter(e.target.value)}
          className="text-xs rounded px-2 py-1 outline-none"
          style={{ background: '#141d2e', color: '#94a3b8', border: '1px solid #1e2d42' }}
        >
          <option value="">All Sources</option>
          {sources.map(s => <option key={s} value={s}>{s}</option>)}
        </select>

        <div className="flex items-center gap-2">
          <span className="text-xs" style={{ color: '#475569' }}>Min score: {minScore}</span>
          <input
            type="range"
            min={0}
            max={100}
            step={10}
            value={minScore}
            onChange={e => setMinScore(Number(e.target.value))}
            className="w-24 accent-blue-500"
          />
        </div>

        <div className="flex gap-1">
          {DIRECTIONS.map(d => (
            <button
              key={d}
              onClick={() => setDirection(d)}
              className="px-2 py-0.5 rounded-full text-xs font-medium transition-colors capitalize"
              style={{
                background: direction === d ? '#1e3a5f' : '#141d2e',
                color: direction === d ? '#60a5fa' : '#64748b',
                border: `1px solid ${direction === d ? '#2563eb' : '#1e2d42'}`,
              }}
            >
              {d}
            </button>
          ))}
        </div>
      </div>

      {/* Article list */}
      <div className="flex-1 overflow-y-auto rounded-lg border" style={{ borderColor: '#1e2d42' }}>
        {loading ? (
          <div className="p-4 space-y-3">
            {[0,1,2,3,4].map(i => (
              <div key={i} className="rounded-lg p-3" style={{ background: '#0d1424', border: '1px solid #1e2d42' }}>
                <LoadingSkeleton lines={3} />
              </div>
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <div className="p-8 text-center">
            <p className="text-sm" style={{ color: '#475569' }}>
              No articles match your filters. Try "Refresh News" to ingest recent articles.
            </p>
          </div>
        ) : (
          <div className="divide-y" style={{ borderColor: '#1a2236' }}>
            {filtered.map(a => {
              const compositeScore = (a.score?.score ?? 0) * 10;
              const isHot = compositeScore > 70;
              return (
                <div
                  key={a.article_id}
                  className="px-4 py-3 cursor-pointer transition-colors"
                  style={{ borderLeft: isHot ? '3px solid #ef444440' : '3px solid transparent' }}
                  onClick={() => setSelectedArticle(a)}
                  onMouseEnter={e => (e.currentTarget.style.background = '#0d1424')}
                  onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium leading-5 mb-1" style={{ color: '#e2e8f0' }}>
                        {a.title}
                      </p>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs px-1.5 py-0.5 rounded" style={{ background: '#1a2236', color: '#64748b' }}>
                          {a.source.replace('rss:', '').replace('newsapi:', '')}
                        </span>
                        <TimeAgo timestamp={a.published_at} />
                        {a.score && <DirectionPill direction={a.score.sentiment_direction} size="xs" />}
                        {a.score?.affected_tickers?.slice(0, 4).map(t => (
                          <span key={t} className="text-[10px] font-mono px-1 rounded" style={{ background: '#1e3a5f', color: '#93c5fd' }}>
                            {t}
                          </span>
                        ))}
                      </div>
                    </div>
                    <div className="flex-shrink-0">
                      {a.score ? <ScoreBadge score={compositeScore} showBar={false} size="sm" /> : null}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Detail slide-over */}
      {selectedArticle && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-end"
          style={{ background: 'rgba(0,0,0,0.6)' }}
          onClick={() => setSelectedArticle(null)}
        >
          <div
            className="h-full w-full max-w-lg overflow-y-auto p-5 flex flex-col gap-4"
            style={{ background: '#0d1424', borderLeft: '1px solid #1e2d42' }}
            onClick={e => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <h2 className="text-base font-semibold leading-6" style={{ color: '#e2e8f0' }}>
                {selectedArticle.title}
              </h2>
              <button
                onClick={() => setSelectedArticle(null)}
                className="mt-0.5 flex-shrink-0 p-1 rounded"
                style={{ color: '#64748b' }}
              >
                <X size={16} />
              </button>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs" style={{ color: '#64748b' }}>
                {selectedArticle.source} · {selectedArticle.author && `${selectedArticle.author} · `}
              </span>
              <TimeAgo timestamp={selectedArticle.published_at} />
              {selectedArticle.url && (
                <a href={selectedArticle.url} target="_blank" rel="noopener noreferrer"
                  className="flex items-center gap-1 text-xs" style={{ color: '#3b82f6' }}>
                  <ExternalLink size={11} /> Open
                </a>
              )}
            </div>

            {selectedArticle.score && (
              <div className="rounded-lg p-3 space-y-2" style={{ background: '#141d2e', border: '1px solid #1e2d42' }}>
                <p className="text-xs uppercase tracking-wide mb-2" style={{ color: '#475569' }}>AI Score Breakdown</p>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <p className="text-[10px]" style={{ color: '#475569' }}>Composite Score</p>
                    <ScoreBadge score={(selectedArticle.score.score) * 10} />
                  </div>
                  <div>
                    <p className="text-[10px]" style={{ color: '#475569' }}>Direction</p>
                    <DirectionPill direction={selectedArticle.score.sentiment_direction} />
                  </div>
                  <div>
                    <p className="text-[10px]" style={{ color: '#475569' }}>Confidence</p>
                    <p className="text-sm font-mono" style={{ color: '#94a3b8' }}>
                      {(selectedArticle.score.confidence * 100).toFixed(0)}%
                    </p>
                  </div>
                  <div>
                    <p className="text-[10px]" style={{ color: '#475569' }}>Affected Tickers</p>
                    <div className="flex flex-wrap gap-1 mt-0.5">
                      {selectedArticle.score.affected_tickers?.map(t => (
                        <span key={t} className="text-[10px] font-mono px-1 rounded" style={{ background: '#1e3a5f', color: '#93c5fd' }}>
                          {t}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
                <div>
                  <p className="text-[10px] mb-1" style={{ color: '#475569' }}>Justification</p>
                  <p className="text-xs leading-4" style={{ color: '#94a3b8' }}>{selectedArticle.score.justification}</p>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
