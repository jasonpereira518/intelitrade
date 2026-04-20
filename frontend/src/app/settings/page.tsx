'use client';

import { useState, useEffect, useCallback } from 'react';
import { ExternalLink } from 'lucide-react';
import { getNewsSources, updateAlertPreferences } from '@/lib/api';
import type { NewsSource } from '@/lib/api';
import { TimeAgo } from '@/components/TimeAgo';
import { LoadingSkeleton } from '@/components/LoadingSkeleton';

const THRESHOLDS = ['critical', 'high', 'moderate'];
const CHANNELS = ['sms', 'email'];

export default function SettingsPage() {
  // Notification preferences state
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [threshold, setThreshold] = useState('high');
  const [channels, setChannels] = useState<string[]>([]);
  const [quietStart, setQuietStart] = useState(22);
  const [quietEnd, setQuietEnd] = useState(8);
  const [cooldown, setCooldown] = useState(60);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState('');
  const [saveError, setSaveError] = useState('');

  // Data sources state
  const [sources, setSources] = useState<NewsSource[]>([]);
  const [sourcesLoading, setSourcesLoading] = useState(true);
  const [sourcesError, setSourcesError] = useState('');

  const fetchSources = useCallback(async () => {
    setSourcesError('');
    try {
      const data = await getNewsSources();
      setSources(data.sources);
    } catch (err) {
      setSourcesError(err instanceof Error ? err.message : 'Failed to load sources');
    } finally {
      setSourcesLoading(false);
    }
  }, []);

  useEffect(() => { fetchSources(); }, [fetchSources]);

  const toggleChannel = (ch: string) => {
    setChannels(prev =>
      prev.includes(ch) ? prev.filter(c => c !== ch) : [...prev, ch]
    );
  };

  const handleSave = async () => {
    setSaving(true);
    setSaveMsg('');
    setSaveError('');
    try {
      await updateAlertPreferences({
        alert_threshold: threshold,
        channels: channels.length > 0 ? channels : undefined,
        quiet_hours_start: quietStart,
        quiet_hours_end: quietEnd,
        cooldown_minutes: cooldown,
      });
      setSaveMsg('Preferences saved');
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="p-4 space-y-4 max-w-2xl">
      {/* Header */}
      <div>
        <h1 className="text-lg font-bold" style={{ color: '#e2e8f0' }}>Settings</h1>
        <p className="text-xs" style={{ color: '#475569' }}>Notification preferences and data source status</p>
      </div>

      {/* Notification preferences */}
      <div className="rounded-lg border" style={{ background: '#0d1424', borderColor: '#1e2d42' }}>
        <div className="px-4 py-2.5" style={{ borderBottom: '1px solid #1e2d42' }}>
          <h2 className="text-sm font-semibold" style={{ color: '#e2e8f0' }}>Notification preferences</h2>
        </div>
        <div className="p-4 space-y-4">
          {/* Contact inputs */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs mb-1.5" style={{ color: '#94a3b8' }}>Phone number</label>
              <input
                type="tel"
                value={phone}
                onChange={e => setPhone(e.target.value)}
                placeholder="+1 555 000 0000"
                className="w-full text-xs rounded px-3 py-1.5 outline-none"
                style={{ background: '#141d2e', color: '#e2e8f0', border: '1px solid #1e2d42' }}
              />
            </div>
            <div>
              <label className="block text-xs mb-1.5" style={{ color: '#94a3b8' }}>Email</label>
              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full text-xs rounded px-3 py-1.5 outline-none"
                style={{ background: '#141d2e', color: '#e2e8f0', border: '1px solid #1e2d42' }}
              />
            </div>
          </div>

          {/* Alert threshold */}
          <div>
            <label className="block text-xs mb-1.5" style={{ color: '#94a3b8' }}>Alert threshold</label>
            <select
              value={threshold}
              onChange={e => setThreshold(e.target.value)}
              className="text-xs rounded px-3 py-1.5 outline-none"
              style={{ background: '#141d2e', color: '#e2e8f0', border: '1px solid #1e2d42' }}
            >
              {THRESHOLDS.map(t => (
                <option key={t} value={t}>{t.charAt(0).toUpperCase() + t.slice(1)}</option>
              ))}
            </select>
          </div>

          {/* Channels */}
          <div>
            <label className="block text-xs mb-2" style={{ color: '#94a3b8' }}>Channels</label>
            <div className="flex gap-4">
              {CHANNELS.map(ch => (
                <label key={ch} className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={channels.includes(ch)}
                    onChange={() => toggleChannel(ch)}
                    className="accent-blue-500"
                  />
                  <span className="text-xs capitalize" style={{ color: '#e2e8f0' }}>{ch.toUpperCase()}</span>
                </label>
              ))}
            </div>
          </div>

          {/* Quiet hours + cooldown */}
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs mb-1.5" style={{ color: '#94a3b8' }}>Quiet hours start (h)</label>
              <input
                type="number"
                min={0}
                max={23}
                value={quietStart}
                onChange={e => setQuietStart(Number(e.target.value))}
                className="w-full text-xs rounded px-3 py-1.5 outline-none"
                style={{ background: '#141d2e', color: '#e2e8f0', border: '1px solid #1e2d42' }}
              />
            </div>
            <div>
              <label className="block text-xs mb-1.5" style={{ color: '#94a3b8' }}>Quiet hours end (h)</label>
              <input
                type="number"
                min={0}
                max={23}
                value={quietEnd}
                onChange={e => setQuietEnd(Number(e.target.value))}
                className="w-full text-xs rounded px-3 py-1.5 outline-none"
                style={{ background: '#141d2e', color: '#e2e8f0', border: '1px solid #1e2d42' }}
              />
            </div>
            <div>
              <label className="block text-xs mb-1.5" style={{ color: '#94a3b8' }}>Cooldown (minutes)</label>
              <input
                type="number"
                min={1}
                value={cooldown}
                onChange={e => setCooldown(Number(e.target.value))}
                className="w-full text-xs rounded px-3 py-1.5 outline-none"
                style={{ background: '#141d2e', color: '#e2e8f0', border: '1px solid #1e2d42' }}
              />
            </div>
          </div>

          {/* Save button */}
          <div className="flex items-center gap-3 pt-1">
            <button
              onClick={handleSave}
              disabled={saving}
              className="px-4 py-1.5 rounded text-xs font-medium"
              style={{ background: '#1e3a5f', color: '#60a5fa', border: '1px solid #2563eb' }}
            >
              {saving ? 'Saving…' : 'Save preferences'}
            </button>
            {saveMsg && <span className="text-xs" style={{ color: '#22c55e' }}>{saveMsg}</span>}
            {saveError && <span className="text-xs" style={{ color: '#ef4444' }}>{saveError}</span>}
          </div>
        </div>
      </div>

      {/* Data sources */}
      <div className="rounded-lg border" style={{ background: '#0d1424', borderColor: '#1e2d42' }}>
        <div className="px-4 py-2.5" style={{ borderBottom: '1px solid #1e2d42' }}>
          <h2 className="text-sm font-semibold" style={{ color: '#e2e8f0' }}>Data sources</h2>
        </div>
        <div className="p-4">
          {sourcesLoading ? (
            <LoadingSkeleton lines={3} />
          ) : sourcesError ? (
            <p className="text-xs" style={{ color: '#ef4444' }}>{sourcesError}</p>
          ) : (
            <div className="space-y-2">
              {sources.map(src => (
                <div
                  key={src.name}
                  className="flex items-center justify-between rounded-lg px-3 py-2.5"
                  style={{ background: '#141d2e', border: '1px solid #1e2d42' }}
                >
                  <div>
                    <p className="text-xs font-medium" style={{ color: '#e2e8f0' }}>{src.name}</p>
                    <p className="text-[10px] mt-0.5" style={{ color: '#475569' }}>
                      {src.requires_key && src.key_env_var ? `Requires ${src.key_env_var}` : 'No key required'}
                    </p>
                  </div>
                  <div className="text-right">
                    <span
                      className="text-[10px] px-1.5 py-0.5 rounded-full"
                      style={{
                        background: src.status === 'active' ? '#14532d' : '#1c1917',
                        color: src.status === 'active' ? '#22c55e' : '#78716c',
                      }}
                    >
                      {src.status}
                    </span>
                    <p className="text-[10px] mt-1" style={{ color: '#475569' }}>
                      {src.articles_in_db.toLocaleString()} articles
                      {src.last_fetch && (
                        <> · <TimeAgo timestamp={src.last_fetch} /></>
                      )}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* About */}
      <div className="rounded-lg border" style={{ background: '#0d1424', borderColor: '#1e2d42' }}>
        <div className="px-4 py-2.5" style={{ borderBottom: '1px solid #1e2d42' }}>
          <h2 className="text-sm font-semibold" style={{ color: '#e2e8f0' }}>About</h2>
        </div>
        <div className="p-4 space-y-2">
          <p className="text-xs" style={{ color: '#94a3b8' }}>
            Intelitrade v0.1.0 — Casual trader intelligence dashboard
          </p>
          <a
            href="/docs"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 text-xs"
            style={{ color: '#3b82f6' }}
          >
            <ExternalLink size={11} /> Backend API docs (Swagger)
          </a>
        </div>
      </div>
    </div>
  );
}
