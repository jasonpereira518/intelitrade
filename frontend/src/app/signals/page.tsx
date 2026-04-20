'use client';

import { useState, useEffect, useCallback } from 'react';
import { RefreshCw, Filter, Heart, Repeat2, MessageCircle, Eye, X as XIcon } from 'lucide-react';
import { getSocialSignals, triggerSocialFetch } from '@/lib/api';
import type { SocialSignal } from '@/lib/types';
import { ScoreBadge } from '@/components/ScoreBadge';
import { DirectionPill } from '@/components/DirectionPill';
import { TimeAgo } from '@/components/TimeAgo';
import { LoadingSkeleton } from '@/components/LoadingSkeleton';

const PLATFORMS = ['all', 'twitter'];

function PlatformIcon({ platform }: { platform: string }) {
  if (platform === 'twitter') {
    return <XIcon size={12} style={{ color: '#1d9bf0' }} />;
  }
  return <span className="text-[10px] font-mono px-1 rounded" style={{ background: '#1a2236', color: '#64748b' }}>{platform}</span>;
}

export default function SignalsPage() {
  const [signals, setSignals] = useState<SocialSignal[]>([]);
  const [loading, setLoading] = useState(true);
  const [fetching, setFetching] = useState(false);
  const [fetchMsg, setFetchMsg] = useState('');
  const [error, setError] = useState('');
  const [minVirality, setMinVirality] = useState(0);
  const [platform, setPlatform] = useState('all');

  const fetchSignals = useCallback(async () => {
    setError('');
    try {
      const data = await getSocialSignals(50);
      setSignals(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load signals');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchSignals(); }, [fetchSignals]);

  const handleFetch = async () => {
    setFetching(true);
    setFetchMsg('');
    try {
      const r = await triggerSocialFetch() as Record<string, number>;
      setFetchMsg(`Fetched ${r.fetched ?? r.total_fetched ?? 0} signals`);
      await fetchSignals();
    } catch {
      setFetchMsg('Fetch failed');
    } finally {
      setFetching(false);
    }
  };

  const filtered = signals.filter(s => {
    if (s.virality_score < minVirality) return false;
    if (platform !== 'all' && s.platform !== platform) return false;
    return true;
  });

  return (
    <div className="p-4 h-full flex flex-col">
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div>
          <h1 className="text-lg font-bold" style={{ color: '#e2e8f0' }}>Social Signals</h1>
          <p className="text-xs" style={{ color: '#475569' }}>
            {filtered.length} of {signals.length} signals
          </p>
        </div>
        <div className="flex items-center gap-2">
          {fetchMsg && <span className="text-xs" style={{ color: '#22c55e' }}>{fetchMsg}</span>}
          <button
            onClick={handleFetch}
            disabled={fetching}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium"
            style={{ background: '#1e3a5f', color: '#60a5fa', border: '1px solid #1e3a5f' }}
          >
            <RefreshCw size={12} className={fetching ? 'animate-spin' : ''} />
            {fetching ? 'Fetching…' : 'Refresh Signals'}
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
          value={platform}
          onChange={e => setPlatform(e.target.value)}
          className="text-xs rounded px-2 py-1 outline-none"
          style={{ background: '#141d2e', color: '#94a3b8', border: '1px solid #1e2d42' }}
        >
          {PLATFORMS.map(p => (
            <option key={p} value={p}>{p === 'all' ? 'All Platforms' : p.charAt(0).toUpperCase() + p.slice(1)}</option>
          ))}
        </select>

        <div className="flex items-center gap-2">
          <span className="text-xs" style={{ color: '#475569' }}>Min virality: {minVirality.toFixed(2)}</span>
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={minVirality}
            onChange={e => setMinVirality(Number(e.target.value))}
            className="w-24 accent-blue-500"
          />
        </div>
      </div>

      {/* Signal list */}
      <div className="flex-1 overflow-y-auto rounded-lg border" style={{ borderColor: '#1e2d42' }}>
        {loading ? (
          <div className="p-4 space-y-3">
            {[0, 1, 2, 3, 4].map(i => (
              <div key={i} className="rounded-lg p-3" style={{ background: '#0d1424', border: '1px solid #1e2d42' }}>
                <LoadingSkeleton lines={3} />
              </div>
            ))}
          </div>
        ) : error ? (
          <div className="p-8 text-center">
            <p className="text-sm mb-1" style={{ color: '#ef4444' }}>{error}</p>
            <p className="text-xs" style={{ color: '#475569' }}>Check that the backend is running and try again.</p>
          </div>
        ) : filtered.length === 0 ? (
          <div className="p-8 text-center">
            <p className="text-sm mb-2" style={{ color: '#475569' }}>
              {signals.length === 0
                ? 'No social signals yet — configure TWITTER_BEARER_TOKEN to enable'
                : 'No signals match your filters. Try lowering the virality threshold.'}
            </p>
            {signals.length === 0 && (
              <p className="text-xs" style={{ color: '#374151' }}>
                Once configured, signals will appear here automatically.
              </p>
            )}
          </div>
        ) : (
          <div className="divide-y" style={{ borderColor: '#1a2236' }}>
            {filtered.map(s => (
              <div
                key={s.signal_id}
                className="px-4 py-3 transition-colors"
                onMouseEnter={e => (e.currentTarget.style.background = '#0d1424')}
                onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
              >
                {/* Author row */}
                <div className="flex items-center gap-2 mb-1.5">
                  <PlatformIcon platform={s.platform} />
                  <span className="text-xs font-mono font-medium" style={{ color: '#93c5fd' }}>
                    @{s.author_handle}
                  </span>
                  <span className="text-[10px]" style={{ color: '#374151' }}>
                    {s.author_followers.toLocaleString()} followers
                  </span>
                  <div className="ml-auto">
                    <TimeAgo timestamp={s.fetched_at} />
                  </div>
                </div>

                {/* Content preview */}
                <p className="text-sm leading-5 mb-2" style={{ color: '#cbd5e1' }}>
                  {s.content.length > 200 ? s.content.slice(0, 200) + '…' : s.content}
                </p>

                {/* Metrics row */}
                <div className="flex items-center gap-4 mb-2">
                  <span className="flex items-center gap-1 text-xs" style={{ color: '#64748b' }}>
                    <Heart size={11} /> {s.likes.toLocaleString()}
                  </span>
                  <span className="flex items-center gap-1 text-xs" style={{ color: '#64748b' }}>
                    <Repeat2 size={11} /> {s.reposts.toLocaleString()}
                  </span>
                  <span className="flex items-center gap-1 text-xs" style={{ color: '#64748b' }}>
                    <MessageCircle size={11} /> {s.replies.toLocaleString()}
                  </span>
                  {s.views !== null && (
                    <span className="flex items-center gap-1 text-xs" style={{ color: '#64748b' }}>
                      <Eye size={11} /> {s.views.toLocaleString()}
                    </span>
                  )}
                </div>

                {/* Virality + sentiment row */}
                <div className="flex items-center gap-3 flex-wrap">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[10px] uppercase tracking-wide" style={{ color: '#475569' }}>Virality</span>
                    <ScoreBadge score={s.virality_score * 100} showBar size="sm" />
                  </div>
                  {s.comment_sentiment_avg !== null && (
                    <DirectionPill
                      direction={s.comment_sentiment_avg > 0.1 ? 'bullish' : s.comment_sentiment_avg < -0.1 ? 'bearish' : 'neutral'}
                      size="xs"
                    />
                  )}
                  {s.article_id && s.linked_article_title && (
                    <a
                      href={`/news#${s.article_id}`}
                      className="text-[10px] truncate max-w-[200px] hover:underline"
                      style={{ color: '#3b82f6' }}
                      title={s.linked_article_title}
                    >
                      {s.linked_article_title}
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
