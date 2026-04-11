'use client';

import { useState, useEffect } from 'react';
import { Sidebar } from '@/components/Sidebar';
import { CoachSidebar } from '@/components/CoachSidebar';
import { LiveIndicator } from '@/components/LiveIndicator';
import { checkHealth } from '@/lib/api';

function timeAgoLabel(d: Date): string {
  const secs = Math.floor((Date.now() - d.getTime()) / 1000);
  if (secs < 60) return 'just now';
  const mins = Math.floor(secs / 60);
  return `${mins}m ago`;
}

export function ClientLayout({ children }: { children: React.ReactNode }) {
  const [coachOpen, setCoachOpen] = useState(false);
  const [isLive, setIsLive] = useState(false);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const [refreshLabel, setRefreshLabel] = useState('');

  useEffect(() => {
    const check = async () => {
      const alive = await checkHealth();
      setIsLive(alive);
      if (alive) setLastRefresh(new Date());
    };
    check();
    const id = setInterval(check, 30_000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    if (!lastRefresh) return;
    const update = () => setRefreshLabel(timeAgoLabel(lastRefresh));
    update();
    const id = setInterval(update, 30_000);
    return () => clearInterval(id);
  }, [lastRefresh]);

  return (
    <div className="flex flex-col" style={{ height: '100vh', overflow: 'hidden' }}>
      {/* Top bar */}
      <header
        className="flex items-center justify-between px-4 flex-shrink-0"
        style={{ height: 40, background: '#0d1424', borderBottom: '1px solid #1e2d42', zIndex: 30 }}
      >
        <div className="flex items-center gap-3">
          <div
            className="w-6 h-6 rounded flex items-center justify-center flex-shrink-0"
            style={{ background: '#2563eb' }}
          >
            <span className="text-white font-bold text-[10px]" style={{ fontFamily: 'JetBrains Mono, monospace' }}>IT</span>
          </div>
          <span className="font-semibold text-sm tracking-widest" style={{ color: '#e2e8f0', letterSpacing: '0.15em' }}>
            INTELITRADE
          </span>
          <span className="text-xs" style={{ color: '#2d3e55', fontFamily: 'JetBrains Mono, monospace' }}>v0.1</span>
        </div>

        <div className="flex items-center gap-4">
          {lastRefresh && (
            <span className="text-xs" style={{ color: '#475569' }}>
              Updated {refreshLabel}
            </span>
          )}
          <LiveIndicator live={isLive} />
          <button
            onClick={() => setCoachOpen(o => !o)}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-medium transition-colors"
            style={{
              background: coachOpen ? '#1e3a5f' : '#141d2e',
              color: coachOpen ? '#60a5fa' : '#64748b',
              border: '1px solid #1e2d42',
            }}
          >
            <span>AI Coach</span>
            <span
              className="w-1.5 h-1.5 rounded-full"
              style={{ background: coachOpen ? '#22c55e' : '#475569' }}
            />
          </button>
        </div>
      </header>

      {/* Body: left nav + main + right coach */}
      <div className="flex flex-1 overflow-hidden">
        <Sidebar />
        <main className="flex-1 overflow-auto" style={{ background: '#0a0e1a' }}>
          {children}
        </main>
        <CoachSidebar isOpen={coachOpen} onToggle={() => setCoachOpen(o => !o)} />
      </div>
    </div>
  );
}
