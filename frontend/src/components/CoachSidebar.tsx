'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import {
  MessageSquare,
  Send,
  Trash2,
  ChevronRight,
  Loader2,
} from 'lucide-react';
import { chatWithCoach, clearCoachHistory, getSuggestedQuestions } from '@/lib/api';
import type { CoachResponse } from '@/lib/types';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  followups?: string[];
  tickers?: string[];
}

function renderMarkdown(text: string): string {
  return text
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code class="font-mono text-blue-300 bg-blue-500/10 px-1 rounded text-xs">$1</code>')
    .replace(/^[-•]\s(.+)$/gm, '<li class="ml-3 list-disc">$1</li>')
    .replace(/\n/g, '<br/>');
}

interface Props {
  isOpen: boolean;
  onToggle: () => void;
}

export function CoachSidebar({ isOpen, onToggle }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [suggestedQuestions, setSuggestedQuestions] = useState<string[]>([]);
  const [currentFollowups, setCurrentFollowups] = useState<string[]>([]);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    getSuggestedQuestions()
      .then(r => setSuggestedQuestions(r.questions))
      .catch(() => {});
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  const sendMessage = useCallback(async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || isLoading) return;

    const userMsg: Message = {
      role: 'user',
      content: trimmed,
      timestamp: new Date(),
    };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setCurrentFollowups([]);
    setIsLoading(true);

    try {
      const res: CoachResponse = await chatWithCoach(trimmed);
      const assistantMsg: Message = {
        role: 'assistant',
        content: res.response,
        timestamp: new Date(),
        followups: res.suggested_followups,
        tickers: res.tickers_mentioned,
      };
      setMessages(prev => [...prev, assistantMsg]);
      setCurrentFollowups(res.suggested_followups ?? []);
    } catch {
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          content: 'Sorry, I couldn\'t reach the AI backend right now. Check that the backend is running.',
          timestamp: new Date(),
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  }, [isLoading]);

  const handleClear = async () => {
    try { await clearCoachHistory(); } catch { /* ignore */ }
    setMessages([]);
    setCurrentFollowups([]);
    setSuggestedQuestions(
      (await getSuggestedQuestions().catch(() => ({ questions: [] }))).questions
    );
  };

  const questionsToShow = currentFollowups.length > 0 ? currentFollowups : suggestedQuestions;

  return (
    <>
      {/* Collapsed toggle button */}
      {!isOpen && (
        <button
          onClick={onToggle}
          className="fixed right-0 top-1/2 -translate-y-1/2 z-40 flex flex-col items-center justify-center gap-1 py-3 px-1 rounded-l-lg transition-colors"
          style={{ background: '#141d2e', border: '1px solid #1e2d42', borderRight: 'none', color: '#64748b' }}
          title="Open AI Coach"
        >
          <MessageSquare size={16} />
          <span className="text-[10px] font-medium [writing-mode:vertical-lr] rotate-180">AI Coach</span>
        </button>
      )}

      {/* Sidebar panel */}
      <aside
        className="flex flex-col h-full overflow-hidden transition-all duration-300 flex-shrink-0"
        style={{
          width: isOpen ? 380 : 0,
          background: '#0d1424',
          borderLeft: isOpen ? '1px solid #1e2d42' : 'none',
          minWidth: isOpen ? 380 : 0,
        }}
      >
        {isOpen && (
          <>
            {/* Header */}
            <div
              className="flex items-center justify-between px-4 py-3 flex-shrink-0"
              style={{ borderBottom: '1px solid #1e2d42' }}
            >
              <div className="flex items-center gap-2">
                <MessageSquare size={16} style={{ color: '#3b82f6' }} />
                <span className="text-sm font-semibold" style={{ color: '#e2e8f0' }}>AI Coach</span>
                <span
                  className="text-[10px] px-1.5 py-0.5 rounded font-medium uppercase tracking-wide"
                  style={{ background: '#1e3a5f', color: '#60a5fa' }}
                >
                  Beta
                </span>
              </div>
              <div className="flex items-center gap-1">
                <button
                  onClick={handleClear}
                  className="p-1.5 rounded transition-colors hover:bg-white/5"
                  style={{ color: '#64748b' }}
                  title="Clear chat"
                >
                  <Trash2 size={14} />
                </button>
                <button
                  onClick={onToggle}
                  className="p-1.5 rounded transition-colors hover:bg-white/5"
                  style={{ color: '#64748b' }}
                  title="Collapse"
                >
                  <ChevronRight size={16} />
                </button>
              </div>
            </div>

            {/* Messages */}
            <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3">
              {messages.length === 0 && (
                <div className="text-center pt-6">
                  <MessageSquare size={32} className="mx-auto mb-3" style={{ color: '#1e2d42' }} />
                  <p className="text-sm font-medium mb-1" style={{ color: '#64748b' }}>
                    Your AI Portfolio Coach
                  </p>
                  <p className="text-xs" style={{ color: '#475569' }}>
                    Ask me about your portfolio, sentiment signals, or market news.
                  </p>
                </div>
              )}

              {messages.map((msg, i) => (
                <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  <div
                    className="max-w-[85%] rounded-lg px-3 py-2 text-sm leading-relaxed"
                    style={
                      msg.role === 'user'
                        ? { background: '#1e3a5f', color: '#e2e8f0' }
                        : { background: '#141d2e', color: '#cbd5e1', border: '1px solid #1e2d42' }
                    }
                  >
                    {msg.role === 'assistant' ? (
                      <div
                        dangerouslySetInnerHTML={{ __html: renderMarkdown(msg.content) }}
                      />
                    ) : (
                      msg.content
                    )}
                    <div className="text-[10px] mt-1" style={{ color: '#475569' }}>
                      {msg.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </div>
                  </div>
                </div>
              ))}

              {isLoading && (
                <div className="flex justify-start">
                  <div
                    className="rounded-lg px-3 py-2.5 flex items-center gap-2"
                    style={{ background: '#141d2e', border: '1px solid #1e2d42' }}
                  >
                    <Loader2 size={14} className="animate-spin" style={{ color: '#3b82f6' }} />
                    <span className="text-xs" style={{ color: '#64748b' }}>Analyzing your portfolio…</span>
                  </div>
                </div>
              )}

              <div ref={bottomRef} />
            </div>

            {/* Suggested questions */}
            {questionsToShow.length > 0 && !isLoading && (
              <div
                className="px-3 pb-2 space-y-1 flex-shrink-0"
                style={{ borderTop: '1px solid #1e2d42' }}
              >
                <p className="text-[10px] uppercase tracking-wide pt-2" style={{ color: '#475569' }}>
                  {currentFollowups.length > 0 ? 'Follow-up' : 'Get started'}
                </p>
                <div className="flex flex-wrap gap-1">
                  {questionsToShow.slice(0, 3).map((q, i) => (
                    <button
                      key={i}
                      onClick={() => sendMessage(q)}
                      className="text-xs px-2 py-1 rounded transition-colors hover:opacity-80 text-left"
                      style={{ background: '#1a2236', color: '#93c5fd', border: '1px solid #1e3a5f' }}
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Input */}
            <div
              className="px-3 pb-3 pt-2 flex gap-2 flex-shrink-0"
              style={{ borderTop: '1px solid #1e2d42' }}
            >
              <input
                ref={inputRef}
                type="text"
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && !e.shiftKey && sendMessage(input)}
                placeholder="Ask about your portfolio…"
                className="flex-1 rounded-lg px-3 py-2 text-sm outline-none transition-colors"
                style={{
                  background: '#141d2e',
                  border: '1px solid #1e2d42',
                  color: '#e2e8f0',
                }}
                onFocus={e => (e.currentTarget.style.borderColor = '#3b82f6')}
                onBlur={e => (e.currentTarget.style.borderColor = '#1e2d42')}
                disabled={isLoading}
              />
              <button
                onClick={() => sendMessage(input)}
                disabled={isLoading || !input.trim()}
                className="w-9 h-9 flex items-center justify-center rounded-lg transition-colors disabled:opacity-40"
                style={{ background: '#2563eb', color: '#fff' }}
              >
                {isLoading ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
              </button>
            </div>
          </>
        )}
      </aside>
    </>
  );
}
