export type Market = "IN" | "US" | "GLOBAL";
export type Exchange = "NSE" | "BSE" | "NYSE" | "NASDAQ" | "SEC" | "NEWS";
export type Sentiment = "STRONGLY_POSITIVE" | "POSITIVE" | "NEUTRAL" | "NEGATIVE" | "STRONGLY_NEGATIVE" | "UNCERTAIN";
export type Importance = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";

export interface Announcement {
  id: string;
  source: string;
  market: Market;
  exchange: Exchange;
  company: string | null;
  ticker: string | null;
  security_code?: string | null;
  cik?: string | null;
  category: string | null;
  headline: string;
  body_text?: string | null;
  url: string | null;
  document_urls: string[];
  published_at: string | null;
  detected_at: string;
  processed_at: string | null;
  notified_at: string | null;
  status: string;
  analysis_error?: string | null;
  ai_sentiment?: Sentiment | null;
  ai_importance?: Importance | null;
  ai_event_type?: string | null;
  ai_summary?: string | null;
  ai_confidence?: number | null;
  ai_review?: boolean | null;
  watchlist?: boolean;
  source_count?: number;
  event_id?: string;
  raw?: Record<string, unknown>;
}

export interface Paged<T> { items: T[]; total: number; page: number; pages: number; page_size?: number }

export interface FinancialFigure { metric: string; value: string; period?: string | null; change?: string | null }

export interface Analysis {
  id: string;
  announcement_id: string;
  company: string | null;
  ticker: string | null;
  event_type: string;
  sentiment: Sentiment;
  importance: Importance;
  confidence: number;
  summary: string;
  reasoning: string;
  key_developments: string[];
  financial_figures: FinancialFigure[];
  potential_opportunities: string[];
  potential_risks: string[];
  affected_sectors: string[];
  time_horizon: string;
  source_reliability: string;
  market_impact_assessment: string;
  investigate_next: string[];
  requires_human_review: boolean;
  processed_at: string;
  five_questions?: {
    what_happened: string; why_it_matters: string | null; metrics_affected: string[]; risks: string[];
    investigate_next: string[]; disclaimer: string;
  };
  meta?: {
    origin: string; chunks: number; model: string; latency_ms: number; guardrail_notes: string[];
    document?: { url: string; ok: boolean; method: string; pages: number; chars: number; error?: string | null; cached?: boolean; metadata?: Record<string, string> } | null;
  };
}

export interface EventSource { source: string; url: string | null; published_at: string | null; detected_at: string; announcement_id: string }

export interface AnnouncementDetail {
  announcement: Announcement;
  analysis: Analysis | null;
  event: { id: string; sources: EventSource[] } | null;
  watchlist: WatchEntry | null;
  timezone: string;
}

export interface WatchEntry {
  id: string; exchange: "NSE" | "BSE" | "US"; symbol: string; name?: string | null; aliases?: string[];
  priority: "normal" | "high"; min_importance?: Importance | null; created_at: string;
  announcement_count?: number; latest?: Announcement | null;
}

export interface SourceHealth {
  source: string; status: "healthy" | "degraded" | "down" | "disabled" | "unknown";
  last_success_at?: string; last_error_at?: string; last_error?: string | null; consecutive_failures?: number; poll_seconds?: number;
  last_stats?: { fetched: number; new: number; duplicate: number; linked: number }; model?: string;
}

export interface DashboardData {
  monitored_companies: number; watchlist_size: number;
  today: { total: number; critical: number; high: number; positive: number; negative: number; watchlist: number };
  ai: { waiting: number; failed: number; analysed_total: number };
  queue: { analysis: number; notify: number; dead: number } | null;
  latest_important: Announcement[];
  sentiment_by_hour: { hour: string; positive: number; negative: number; neutral: number }[];
  sources: SourceHealth[]; timezone: string;
}

export interface ServiceStatus { status: "up" | "down"; latency_ms?: number; error?: string; [k: string]: unknown }
export interface ServicesHealth {
  mongodb: ServiceStatus; redis: ServiceStatus; ollama: ServiceStatus & { models?: string[]; model_installed?: boolean; configured_model?: string };
  ai_worker: SourceHealth | { status: "unknown"; note?: string }; collectors: SourceHealth[];
}

export interface NotificationItem {
  id: string; channel: "telegram" | "email" | "digest" | "all"; status: "sent" | "pending" | "deferred" | "failed" | "failed_permanent" | "skipped";
  reason: string; title: string; ticker?: string | null; priority: string; attempts: number; error?: string | null;
  created_at: string; sent_at?: string | null; next_attempt_at?: string | null; announcement_id?: string | null;
}

export interface RuntimeSettings {
  ai: { model: string; temperature: number; num_ctx: number; num_gpu: number; timeout_seconds: number; max_retries: number; max_doc_chars: number };
  notifications: {
    telegram_enabled: boolean; email_enabled: boolean; min_importance: Importance; watchlist_all: boolean;
    notify_positive: boolean; notify_negative: boolean; notify_neutral: boolean;
    quiet_hours: { enabled: boolean; start: string; end: string; critical_bypass: boolean };
    cooldown_minutes: number; daily_summary: { enabled: boolean; time: string };
    smtp_host: string; smtp_port: number; email_from: string; email_to: string;
  };
  collectors: Record<string, number | boolean>;
  timezone: string; retention_days: number;
  secrets_configured: Record<string, boolean>; encryption_available: boolean;
}

export interface RssFeed { id: string; url: string; market: Market; enabled: boolean }

export interface CompanyData {
  profile: {
    ticker: string; company: string | null; market: Market; exchanges: string[]; cik?: string | null; security_code?: string | null;
    announcement_count: number; on_watchlist: boolean; watchlist_id?: string | null;
    top_categories: { category: string; count: number }[]; sentiment_mix: Record<string, number>;
  };
  announcements: Announcement[]; financial_results: Announcement[];
  timeline: { id: string; at: string; headline: string; event_type?: string | null; importance?: Importance | null; sentiment?: Sentiment | null }[];
  page: number; pages: number;
}
