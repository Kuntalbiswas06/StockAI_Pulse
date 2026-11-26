import { Link } from "react-router-dom";
import { ExternalLink, Star, Layers, AlertCircle } from "lucide-react";
import { ExchangeTag, ImportanceBadge, SentimentBadge } from "@/components/badges";
import { cn, fmtLatency, fmtTime, latencySeconds, sentimentMeta } from "@/lib/utils";
import { useApp } from "@/context/AppContext";
import { useLiveState } from "@/hooks/useLive";
import type { Announcement } from "@/types";

export function Times({ a, className }: { a: Pick<Announcement, "published_at" | "detected_at">; className?: string }) {
  const { timezone } = useApp();
  const lat = fmtLatency(latencySeconds(a.published_at, a.detected_at));
  return (
    <div className={cn("mono text-[11px] leading-snug text-faint", className)}>
      <div>Published {fmtTime(a.published_at, timezone, { date: true })}</div>
      <div title={lat}>Detected {fmtTime(a.detected_at, timezone, { date: true, seconds: true })}</div>
    </div>
  );
}

export function NewsRow({ a }: { a: Announcement }) {
  const { freshIds } = useLiveState();
  const bar = a.ai_sentiment ? sentimentMeta[a.ai_sentiment].bar : "bg-line-2";
  const waiting = a.status === "pending";
  return (
    <article className={cn("group relative border-b border-line px-4 py-4 pl-5 transition-colors last:border-b-0 hover:bg-ink/[0.03] md:px-6 md:pl-7", freshIds.has(a.id) && "arrive")}>
      <span className={cn("absolute inset-y-3 left-0 w-[3px] rounded-full", bar)} aria-hidden />
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {a.watchlist && <Star className="size-3.5 fill-accent text-accent" aria-label="On your watchlist" />}
        <span className="font-medium">{a.company ?? a.ticker ?? "Market news"}</span>
        {a.ticker && <span className="mono text-xs text-accent">{a.ticker}</span>}
        <ExchangeTag exchange={a.exchange} />
        <ImportanceBadge value={a.ai_importance} />
        <SentimentBadge value={a.ai_sentiment} pending={waiting} />
        {a.status === "analysis_failed" && <span className="flex items-center gap-1 text-xs text-neg"><AlertCircle className="size-3" />AI failed</span>}
        {(a.source_count ?? 1) > 1 && <span className="flex items-center gap-1 text-xs text-muted"><Layers className="size-3" />{a.source_count} sources</span>}
      </div>
      <Link to={`/intel/${a.id}`} className="display mt-1.5 block break-words text-[clamp(20px,1.9vw,27px)] leading-[1.1] transition-colors hover:text-accent">{a.headline}</Link>
      {a.ai_summary && <p className="mt-2 line-clamp-2 max-w-[80ch] text-sm leading-relaxed text-muted">{a.ai_summary}</p>}
      <div className="mt-2 flex flex-wrap items-end justify-between gap-2">
        <Times a={a} />
        <div className="flex items-center gap-3 text-xs text-muted">
          {a.ai_event_type && <span className="hidden sm:inline">{a.ai_event_type}</span>}
          <span className="mono">{a.source}</span>
          {a.url && <a href={a.url} target="_blank" rel="noopener noreferrer" className="label inline-flex items-center gap-1 hover:text-accent">Original<ExternalLink className="size-3" /></a>}
        </div>
      </div>
    </article>
  );
}

export function NewsRowSkeleton() {
  return <div className="space-y-2 border-b border-line p-5"><div className="h-4 w-1/3 animate-pulse rounded bg-panel-2" /><div className="h-4 w-4/5 animate-pulse rounded bg-panel-2" /><div className="h-3 w-1/2 animate-pulse rounded bg-panel-2" /></div>;
}
