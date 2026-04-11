'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  LayoutDashboard,
  Briefcase,
  Newspaper,
  Activity,
  Settings,
} from 'lucide-react';

const NAV = [
  { href: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { href: '/portfolio', icon: Briefcase, label: 'Portfolio' },
  { href: '/news', icon: Newspaper, label: 'News' },
  { href: '/signals', icon: Activity, label: 'Signals' },
  { href: '/settings', icon: Settings, label: 'Settings' },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <nav
      className="flex flex-col items-center py-4 gap-1 flex-shrink-0"
      style={{ width: 56, background: '#0d1424', borderRight: '1px solid #1e2d42' }}
    >
      {/* Logo mark */}
      <div
        className="w-8 h-8 rounded-lg flex items-center justify-center mb-4 flex-shrink-0"
        style={{ background: '#2563eb' }}
      >
        <span className="text-white font-bold text-sm font-mono">IT</span>
      </div>

      {NAV.map(({ href, icon: Icon, label }) => {
        const active = pathname === href || (href !== '/' && pathname.startsWith(href));
        return (
          <Link
            key={href}
            href={href}
            title={label}
            className="relative group w-10 h-10 flex items-center justify-center rounded-lg transition-colors"
            style={{
              background: active ? '#1e3a5f' : 'transparent',
              color: active ? '#60a5fa' : '#64748b',
            }}
            onMouseEnter={e => {
              if (!active) (e.currentTarget as HTMLElement).style.background = '#1a2236';
            }}
            onMouseLeave={e => {
              if (!active) (e.currentTarget as HTMLElement).style.background = 'transparent';
            }}
          >
            <Icon size={18} />
            {/* Tooltip */}
            <span
              className="absolute left-full ml-2 px-2 py-1 rounded text-xs font-medium pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity whitespace-nowrap z-50"
              style={{ background: '#1e2d42', color: '#e2e8f0' }}
            >
              {label}
            </span>
          </Link>
        );
      })}
    </nav>
  );
}
