import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { Importance, Sentiment } from "@/types";

export const cn = (...i: ClassValue[]) => twMerge(clsx(i));

export function fmtTime(iso: string | null | undefined, tz: string, opts: { seconds?: boolean; date?: boolean } = {}): string {
  if (!iso) return "not provided by source";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "invalid time";
  const f: Intl.DateTimeFormatOptions = {
    timeZone: tz, hour: "2-digit", minute: "2-digit", hour12: true,
    ...(opts.seconds ? { second: "2-digit" } : {}),
    ...(opts.date ? { day: "2-digit", month: "short" } : {}),
  };
  return new Intl.DateTimeFormat("en-GB", f).format(d).replace(",", "");
}

export function relTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${Math.floor(s)}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

/** Seconds between publication and detection, only when both are real. */
export function latencySeconds(pub: string | null | undefined, det: string | null | undefined): number | null {
  if (!pub || !det) return null;
  const s = (new Date(det).getTime() - new Date(pub).getTime()) / 1000;
  return s >= 0 ? s : null;
}
export function fmtLatency(s: number | null): string {
  if (s === null) return "";
  if (s < 90) return `${Math.round(s)}s after publication`;
  if (s < 5400) return `${Math.round(s / 60)}m after publication`;
  return `${(s / 3600).toFixed(1)}h after publication`;
}

export const sentimentMeta: Record<Sentiment, { label: string; text: string; bg: string; bar: string }> = {
  STRONGLY_POSITIVE: { label: "Strongly positive", text: "text-pos", bg: "bg-pos/15", bar: "bg-pos" },
  POSITIVE: { label: "Positive", text: "text-pos", bg: "bg-pos/10", bar: "bg-pos/80" },
  NEUTRAL: { label: "Neutral", text: "text-neu", bg: "bg-neu/10", bar: "bg-neu/40" },
  NEGATIVE: { label: "Negative", text: "text-neg", bg: "bg-neg/10", bar: "bg-neg/80" },
  STRONGLY_NEGATIVE: { label: "Strongly negative", text: "text-neg", bg: "bg-neg/15", bar: "bg-neg" },
  UNCERTAIN: { label: "Uncertain", text: "text-info", bg: "bg-info/10", bar: "bg-info/60" },
};

export const importanceMeta: Record<Importance, { label: string; text: string; bg: string; rank: number }> = {
  CRITICAL: { label: "Critical", text: "text-crit", bg: "bg-crit/15", rank: 3 },
  HIGH: { label: "High", text: "text-accent", bg: "bg-accent/15", rank: 2 },
  MEDIUM: { label: "Medium", text: "text-info", bg: "bg-info/10", rank: 1 },
  LOW: { label: "Low", text: "text-muted", bg: "bg-muted/10", rank: 0 },
};

export const exchangeLabel = (e: string) => (e === "NEWS" ? "News" : e);
export const pct = (n: number) => `${Math.round(n * 100)}%`;
