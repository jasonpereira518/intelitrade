import type {
  AlertHistoryResponse,
  Article,
  CoachMessage,
  CoachResponse,
  HedgingResponse,
  ImpactAlerts,
  ImpactReport,
  PortfolioExposure,
  PortfolioPosition,
  SocialSignal,
  SuggestedQuestions,
} from './types';

const BASE = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';
const USER_ID = 'test-user';

async function get<T>(path: string, params?: Record<string, string | number>): Promise<T> {
  const url = new URL(`${BASE}${path}`);
  if (params) {
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null) url.searchParams.set(k, String(v));
    });
  }
  try {
    const res = await fetch(url.toString(), { cache: 'no-store' });
    if (!res.ok) throw new Error(`GET ${path} → ${res.status} ${res.statusText}`);
    return res.json() as Promise<T>;
  } catch (err) {
    if (err instanceof TypeError && err.message.includes('fetch')) {
      throw new Error(`Cannot reach backend at ${BASE}. Is it running? (${path})`);
    }
    throw err;
  }
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  try {
    const res = await fetch(`${BASE}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      cache: 'no-store',
    });
    if (!res.ok) throw new Error(`POST ${path} → ${res.status} ${res.statusText}`);
    return res.json() as Promise<T>;
  } catch (err) {
    if (err instanceof TypeError && err.message.includes('fetch')) {
      throw new Error(`Cannot reach backend at ${BASE}. Is it running? (${path})`);
    }
    throw err;
  }
}

async function put<T>(path: string, body?: unknown): Promise<T> {
  try {
    const res = await fetch(`${BASE}${path}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      cache: 'no-store',
    });
    if (!res.ok) throw new Error(`PUT ${path} → ${res.status} ${res.statusText}`);
    return res.json() as Promise<T>;
  } catch (err) {
    if (err instanceof TypeError && err.message.includes('fetch')) {
      throw new Error(`Cannot reach backend at ${BASE}. Is it running? (${path})`);
    }
    throw err;
  }
}

async function del<T>(path: string, params?: Record<string, string>): Promise<T> {
  const url = new URL(`${BASE}${path}`);
  if (params) {
    Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, v));
  }
  try {
    const res = await fetch(url.toString(), { method: 'DELETE', cache: 'no-store' });
    if (!res.ok) throw new Error(`DELETE ${path} → ${res.status} ${res.statusText}`);
    return res.json() as Promise<T>;
  } catch (err) {
    if (err instanceof TypeError && err.message.includes('fetch')) {
      throw new Error(`Cannot reach backend at ${BASE}. Is it running? (${path})`);
    }
    throw err;
  }
}

// ─── Health ───────────────────────────────────────────────────────────────────

export async function checkHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${BASE}/health`, { cache: 'no-store' });
    return res.ok;
  } catch {
    return false;
  }
}

// ─── Portfolio ────────────────────────────────────────────────────────────────

export const getHoldings = () =>
  get<PortfolioPosition[]>('/portfolio/holdings', { user_id: USER_ID });

export const getExposure = () =>
  get<PortfolioExposure[]>('/portfolio/exposure', { user_id: USER_ID });

export const syncPortfolio = () =>
  post<{ positions_synced: number; total_value: number }>('/portfolio/sync', { user_id: USER_ID });

// ─── Impact ───────────────────────────────────────────────────────────────────

export const getImpactReport = () =>
  get<ImpactReport>('/impact/report', { user_id: USER_ID });

export const getImpactAlerts = () =>
  get<ImpactAlerts>('/impact/alerts', { user_id: USER_ID });

export const getHedgingSuggestions = (urgency?: string) =>
  get<HedgingResponse>('/impact/hedging', urgency ? { user_id: USER_ID, urgency } : { user_id: USER_ID });

// ─── News ─────────────────────────────────────────────────────────────────────

export const getArticles = (limit = 30, hours = 24, source?: string) =>
  get<Article[]>('/news/articles', {
    limit,
    hours,
    ...(source ? { source } : {}),
  });

export const triggerIngest = () =>
  post<Record<string, unknown>>('/news/ingest');

// ─── Social ───────────────────────────────────────────────────────────────────

export const getSocialSignals = (limit = 20, minVirality?: number) =>
  get<SocialSignal[]>('/social/signals', {
    limit,
    ...(minVirality !== undefined ? { min_virality: minVirality } : {}),
  });

export const triggerSocialFetch = () =>
  post<Record<string, unknown>>('/social/fetch');

// ─── Alerts ───────────────────────────────────────────────────────────────────

export const getAlertHistory = (limit = 50) =>
  get<AlertHistoryResponse>('/alerts/history', { user_id: USER_ID, limit });

export const triggerAlertCheck = (phone?: string, email?: string) =>
  post<Record<string, unknown>>('/alerts/check', {
    user_id: USER_ID,
    ...(phone ? { phone } : {}),
    ...(email ? { email } : {}),
  });

// ─── Coach ────────────────────────────────────────────────────────────────────

export const chatWithCoach = (message: string) =>
  post<CoachResponse>('/coach/chat', { user_id: USER_ID, message });

export const getCoachHistory = () =>
  get<{ user_id: string; message_count: number; history: CoachMessage[] }>('/coach/history', {
    user_id: USER_ID,
  });

export const clearCoachHistory = () =>
  del<{ user_id: string; cleared: boolean }>('/coach/history', { user_id: USER_ID });

export const getSuggestedQuestions = () =>
  get<SuggestedQuestions>('/coach/suggested-questions', { user_id: USER_ID });

// ─── News Sources ─────────────────────────────────────────────────────────────

export interface NewsSource {
  name: string;
  type: string;
  status: string;
  requires_key: boolean;
  key_env_var?: string;
  articles_in_db: number;
  last_fetch?: string | null;
}

export const getNewsSources = () =>
  get<{ sources: NewsSource[] }>('/news/sources');

// ─── Alert Preferences ───────────────────────────────────────────────────────

export interface AlertPreferences {
  alert_threshold?: string;
  channels?: string[];
  quiet_hours_start?: number;
  quiet_hours_end?: number;
  cooldown_minutes?: number;
}

export const updateAlertPreferences = (prefs: AlertPreferences) =>
  put<{ user_id: string; preferences: AlertPreferences }>('/alerts/preferences', {
    user_id: USER_ID,
    ...prefs,
  });
