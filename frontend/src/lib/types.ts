// ─── Portfolio ───────────────────────────────────────────────────────────────

export interface PortfolioPosition {
  ticker: string;
  shares: number;
  avg_cost_basis: number;
  current_price: number | null;
  position_type: string;
  broker_source: string;
  total_value: number;
  security_name: string | null;
  security_type: string | null;
  synced_at: string;
}

export interface PortfolioExposure {
  ticker: string;
  shares: number;
  value: number;
  avg_sentiment_score: number;
  sentiment_direction: string;
  signal_count: number;
  urgency: string;
}

// ─── Impact ──────────────────────────────────────────────────────────────────

export interface PositionImpact {
  ticker: string;
  sector: string;
  shares: number;
  value: number;
  avg_composite_score: number;
  sentiment_direction: string;
  signal_count: number;
  estimated_impact_pct: number;
  estimated_impact_usd: number;
  urgency: string;
  action: string;
}

export interface HedgingSuggestion {
  ticker: string;
  hedge_ticker: string;
  hedge_type: string;
  rationale: string;
  urgency: string;
}

export interface ImpactReport {
  user_id: string;
  generated_at: string;
  total_portfolio_value: number;
  total_at_risk_value: number;
  positions: PositionImpact[];
  hedging_suggestions: HedgingSuggestion[];
}

export interface ImpactAlerts {
  user_id: string;
  generated_at: string;
  alert_count: number;
  total_at_risk_value: number;
  alerts: PositionImpact[];
}

export interface HedgingResponse {
  user_id: string;
  generated_at: string;
  suggestion_count: number;
  suggestions: HedgingSuggestion[];
}

// ─── News ─────────────────────────────────────────────────────────────────────

export interface ArticleScore {
  score_id: string;
  score: number;
  sentiment_direction: string;
  affected_tickers: string[];
  confidence: number;
  justification: string;
  scored_at: string;
}

export interface Article {
  article_id: string;
  title: string;
  url: string | null;
  author: string | null;
  source: string;
  published_at: string;
  fetched_at: string;
  score: ArticleScore | null;
}

// ─── Social ───────────────────────────────────────────────────────────────────

export interface SocialSignal {
  signal_id: string;
  platform: string;
  post_id: string;
  author_handle: string;
  author_followers: number;
  content: string;
  likes: number;
  reposts: number;
  replies: number;
  views: number | null;
  virality_score: number;
  comment_sentiment_avg: number | null;
  fetched_at: string;
  article_id: string | null;
  linked_article_title: string | null;
}

// ─── Alerts ───────────────────────────────────────────────────────────────────

export interface AlertRecord {
  id: string;
  alert_type: string;
  triggered_at: string;
  delivered_at: string | null;
  status: string;
  tickers: string[];
  sentiment_direction: string;
  score: number;
  message_preview: string;
}

export interface AlertHistoryResponse {
  user_id: string;
  count: number;
  alerts: AlertRecord[];
}

// ─── Coach ────────────────────────────────────────────────────────────────────

export interface CoachMessage {
  role: 'user' | 'model';
  content: string;
  timestamp: string;
}

export interface CoachResponse {
  response: string;
  context_used: string[];
  suggested_followups: string[];
  tickers_mentioned: string[];
}

export interface SuggestedQuestions {
  user_id: string;
  has_portfolio: boolean;
  questions: string[];
}

// ─── Live feed ────────────────────────────────────────────────────────────────

export type FeedItem =
  | ({ kind: 'article' } & Article)
  | ({ kind: 'signal' } & SocialSignal);
