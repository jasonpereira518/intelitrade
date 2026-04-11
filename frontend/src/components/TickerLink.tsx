'use client';

import Link from 'next/link';

interface Props {
  ticker: string;
  className?: string;
}

export function TickerLink({ ticker, className = '' }: Props) {
  return (
    <Link
      href={`/portfolio?ticker=${ticker}`}
      className={`font-mono font-bold text-blue-400 hover:text-blue-300 transition-colors ${className}`}
    >
      {ticker}
    </Link>
  );
}
