import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ExternalLink, FileText, RefreshCw, ShieldCheck, Star } from "lucide-react";
import { Badge, Button, Card, CardHeader, Empty, ErrorBox, PageHead, Skeleton, chipClass } from "@/components/ui/primitives";
import { ExchangeTag, ImportanceBadge, SentimentBadge } from "@/components/badges";
import { useApp } from "@/context/AppContext";
import { cn, fmtLatency, fmtTime, latencySeconds, pct, sentimentMeta } from "@/lib/utils";
import { get, post } from "@/services/api";
import type { Announcement, AnnouncementDetail, Paged } from "@/types";

const HORIZON: Record<string, string> = { IMMEDIATE: "Immediate", SHORT_TERM: "Short term", MEDIUM_TERM: "Medium term", LONG_TERM: "Long term", UNCLEAR: "Unclear" };
const IMPACT: Record<string, string> = { POTENTIALLY_SIGNIFICANT: "Potentially significant", MODERATE: "Moderate", MINOR: "Minor", UNCLEAR: "Unclear" };

function List({ selected }: { selected?: string }) {
  const [imp, setImp] = useState("");
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["announcements", "intel-list", imp],
    queryFn: () => get<Paged<Announcement>>("/api/announcements", { analysed: true, importance: imp, page_size: 40 }),
  });
  return (
    <Card className="overflow-hidden">
      <div className="flex gap-1.5 overflow-x-auto border-b border-line p-3 no-scrollbar">
        {[["", "All"], ["CRITICAL,HIGH", "Critical + High"], ["MEDIUM", "Medium"], ["LOW", "Low"]].map(([v, l]) => (
          <button key={v} onClick={() => setImp(v)} aria-pressed={imp === v} className={chipClass(imp === v)}>{l}</button>))}
      </div>
      {error ? <ErrorBox error={error} retry={() => refetch()} /> : isLoading ? <Skeleton className="m-3 h-40" /> : data?.items.length === 0 ? <Empty title="No analysed announcements yet" hint="Once the AI worker finishes its first analysis, results are listed here." /> : (
        <ul className="max-h-[calc(100dvh-16rem)] divide-y divide-line overflow-y-auto">
          {data?.items.map((a) => (
            <li key={a.id}><Link to={`/intel/${a.id}`} className={cn("block border-l-2 px-4 py-3 transition-colors hover:bg-ink/[0.03]", selected === a.id ? "border-accent bg-ink/[0.05]" : "border-transparent")}>
              <div className="flex items-center gap-1.5"><span className="mono text-xs text-accent">{a.ticker ?? a.exchange}</span><ImportanceBadge value={a.ai_importance} /><SentimentBadge value={a.ai_sentiment} /></div>
              <div className="display mt-1.5 line-clamp-2 text-[19px] leading-[1.1]">{a.headline}</div></Link></li>))}
        </ul>)}
    </Card>
  );
}

function Bullets({ items, empty, tone }: { items: string[]; empty: string; tone?: string }) {
  if (!items.length) return <p className="text-sm text-muted">{empty}</p>;
  return <ul className="space-y-1.5 text-sm">{items.map((t, i) => <li key={i} className="flex gap-2"><span className={cn("mt-2 size-1.5 shrink-0 rounded-full", tone ?? "bg-muted")} /><span>{t}</span></li>)}</ul>;
}

function Detail({ id }: { id: string }) {
  const { timezone, toast } = useApp();
  const qc = useQueryClient();
  const nav = useNavigate();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["announcements", "detail", id], queryFn: () => get<AnnouncementDetail>(`/api/announcements/${id}`), refetchInterval: (q) => (q.state.data?.analysis ? false : 8000) });
  const re = useMutation({ mutationFn: () => post(`/api/announcements/${id}/reanalyze`), onSuccess: () => { toast("ok", "Queued for re-analysis"); qc.invalidateQueries({ queryKey: ["announcements"] }); }, onError: (e: Error) => toast("error", e.message) });

  if (error) return <ErrorBox error={error} retry={() => refetch()} />;
  if (isLoading || !data) return <div className="space-y-3"><Skeleton className="h-28" /><Skeleton className="h-64" /></div>;
  const { announcement: a, analysis: ai, event, watchlist } = data;
  const lat = fmtLatency(latencySeconds(a.published_at, a.detected_at));

  return (
    <div className="space-y-4">
      <button onClick={() => nav("/intel")} className="label flex items-center gap-1 text-muted hover:text-ink lg:hidden"><ArrowLeft className="size-4" />Back to list</button>
      <Card className="p-5 md:p-6">
        <div className="flex flex-wrap items-center gap-2">
          {watchlist && <Star className="size-4 fill-accent text-accent" aria-label="On your watchlist" />}
          <h1 className="display text-[clamp(30px,3.4vw,52px)]">{a.company ?? a.ticker ?? "Market news"}</h1>
          {a.ticker && <Link to={`/company/${a.ticker}`} className="mono text-accent hover:underline">{a.ticker}</Link>}
          <ExchangeTag exchange={a.exchange} />
        </div>
        <p className="mt-2 max-w-[75ch] text-[16px] text-muted">{a.headline}</p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <ImportanceBadge value={ai?.importance ?? a.ai_importance} /><SentimentBadge value={ai?.sentiment ?? a.ai_sentiment} pending={a.status === "pending"} />
          {ai && <Badge className="bg-panel-2 text-muted">{ai.event_type}</Badge>}
          {ai?.requires_human_review && <Badge className="bg-accent/15 text-accent gap-1"><AlertTriangle className="size-3" />Review manually</Badge>}
        </div>
        <div className="mt-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
          {[["Published", a.published_at], ["Detected", a.detected_at], ["Analysed", a.processed_at], ["Notified", a.notified_at]].map(([l, v]) => (
            <div key={l as string}><div className="text-muted">{l}</div><div className="mono mt-0.5">{v ? fmtTime(v as string, timezone, { date: true, seconds: true }) : l === "Published" ? "not provided by source" : "not yet"}</div></div>))}
        </div>
        {lat && <p className="mt-2 text-xs text-muted">Detected {lat}.</p>}
        <div className="mt-4 flex flex-wrap gap-2">
          {a.url && <a href={a.url} target="_blank" rel="noopener noreferrer"><Button size="sm"><ExternalLink className="size-4" />Original announcement</Button></a>}
          <Button size="sm" onClick={() => re.mutate()} loading={re.isPending}><RefreshCw className="size-4" />Re-run analysis</Button>
        </div>
      </Card>

      {!ai ? (
        <Card className="p-4 text-sm">
          <p className="font-medium">{a.status === "analysis_failed" ? "The AI could not analyse this announcement" : "Waiting for AI analysis"}</p>
          <p className="mt-1 text-muted">{a.analysis_error ?? "This announcement is queued. The page refreshes automatically when the analysis is ready."}</p>
          {a.body_text && <p className="mt-3 whitespace-pre-wrap border-t border-line pt-3 text-muted">{a.body_text}</p>}
        </Card>
      ) : (
        <>
          <Card>
            <CardHeader title="Summary" action={<span className="num text-xs text-muted">AI confidence {pct(ai.confidence)}</span>} />
            <div className="space-y-3 p-4">
              <p className="display max-w-[60ch] text-[clamp(22px,2vw,30px)] leading-[1.2]">{ai.summary}</p>
              {ai.reasoning && <div><div className="label text-faint">Why the AI rated it this way</div><p className="mt-0.5 text-sm">{ai.reasoning}</p></div>}
              <div className="flex gap-6 text-sm"><div><div className="label text-faint">Time horizon</div>{HORIZON[ai.time_horizon] ?? ai.time_horizon}</div><div><div className="label text-faint">Possible market impact</div>{IMPACT[ai.market_impact_assessment] ?? ai.market_impact_assessment}</div></div>
              <div className="h-1.5 overflow-hidden rounded bg-panel-2" aria-hidden><div className={cn("h-full", sentimentMeta[ai.sentiment].bar)} style={{ width: pct(ai.confidence) }} /></div>
            </div>
          </Card>

          <div className="grid gap-3 md:grid-cols-2">
            <Card><CardHeader title="Key developments (from the source)" /><div className="p-4"><Bullets items={ai.key_developments} empty="None extracted." /></div></Card>
            <Card><CardHeader title="Financial figures (verbatim from the source)" />
              <div className="p-4">{ai.financial_figures.length === 0 ? <p className="text-sm text-muted">No figures stated in the source text.</p> : (
                <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-xs text-muted"><th className="pb-1 pr-3 font-normal">Metric</th><th className="pb-1 pr-3 font-normal">Value</th><th className="pb-1 font-normal">Period / change</th></tr></thead>
                  <tbody>{ai.financial_figures.map((f, i) => <tr key={i} className="border-t border-line"><td className="py-1.5 pr-3">{f.metric}</td><td className="mono py-1.5 pr-3">{f.value}</td><td className="py-1.5 text-muted">{[f.period, f.change].filter(Boolean).join(" · ") || "-"}</td></tr>)}</tbody></table></div>)}</div></Card>
            <Card><CardHeader title="Potential opportunities (AI interpretation)" /><div className="p-4"><Bullets items={ai.potential_opportunities} empty="None identified." tone="bg-pos" /></div></Card>
            <Card><CardHeader title="Potential risks (AI interpretation)" /><div className="p-4"><Bullets items={ai.potential_risks} empty="None identified." tone="bg-neg" /></div></Card>
          </div>

          <Card>
            <CardHeader title="What an investor could check next" />
            <div className="grid gap-4 p-4 md:grid-cols-2">
              <Bullets items={ai.investigate_next} empty="No follow-up suggested." tone="bg-info" />
              <div className="text-sm"><div className="label text-faint">Affected sectors</div><div className="mt-1 flex flex-wrap gap-1.5">{ai.affected_sectors.length ? ai.affected_sectors.map((s) => <Badge key={s} className="bg-panel-2">{s}</Badge>) : <span className="text-muted">Not specified</span>}</div>
                {ai.five_questions?.metrics_affected.length ? <><div className="mt-3 text-xs text-muted">Metrics that could be affected</div><div className="mt-1 flex flex-wrap gap-1.5">{ai.five_questions.metrics_affected.map((s) => <Badge key={s} className="bg-panel-2">{s}</Badge>)}</div></> : null}</div>
            </div>
          </Card>

          <Card>
            <CardHeader title="Source verification" action={<ShieldCheck className="size-4 text-pos" />} />
            <div className="space-y-3 p-4 text-sm">
              <div className="grid gap-3 sm:grid-cols-3">
                <div><div className="label text-faint">Source reliability</div>{ai.source_reliability === "OFFICIAL" ? "Official exchange filing" : ai.source_reliability === "REPUTABLE_MEDIA" ? "News media" : "Unverified"}</div>
                <div><div className="label text-faint">Text analysed</div>{ai.meta?.origin ?? "unknown"}</div>
                <div><div className="label text-faint">Model</div><span className="mono">{ai.meta?.model}</span>{ai.meta ? <span className="text-muted"> · {(ai.meta.latency_ms / 1000).toFixed(1)}s{ai.meta.chunks > 1 ? ` · ${ai.meta.chunks} chunks` : ""}</span> : null}</div>
              </div>
              {ai.meta?.document && <p className="flex items-start gap-2 text-muted"><FileText className="mt-0.5 size-4 shrink-0" /><span>PDF: {ai.meta.document.ok ? `${ai.meta.document.pages} pages, ${ai.meta.document.chars.toLocaleString()} characters via ${ai.meta.document.method === "ocr" ? "OCR" : "text extraction"}${ai.meta.document.cached ? " (cached download)" : ""}` : `not usable (${ai.meta.document.error ?? "unknown"})`}</span></p>}
              {ai.meta?.guardrail_notes.length ? <div className="rounded-xl border border-accent/30 bg-accent/5 p-3"><div className="mb-1 text-xs font-medium text-accent">Automatic checks applied</div><ul className="list-disc space-y-0.5 pl-4 text-xs text-muted">{ai.meta.guardrail_notes.map((n, i) => <li key={i}>{n}</li>)}</ul></div> : null}
              {event && event.sources.length > 0 && <div><div className="mb-1 text-xs text-muted">Reported by {event.sources.length} source{event.sources.length > 1 ? "s" : ""}</div>
                <ul className="space-y-1">{event.sources.map((s, i) => <li key={i} className="flex flex-wrap items-center gap-2"><span className="mono text-xs">{s.source}</span><span className="label text-faint">published {fmtTime(s.published_at, timezone, { date: true })}, detected {fmtTime(s.detected_at, timezone, { date: true, seconds: true })}</span>{s.url && <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-xs text-accent hover:underline">open</a>}</li>)}</ul></div>}
              <p className="border-t border-line pt-3 text-xs text-muted">{ai.five_questions?.disclaimer ?? "AI interpretation. Not investment advice or a price prediction."}</p>
            </div>
          </Card>
        </>
      )}

      {a.body_text && ai && (
        <Card><CardHeader title="Original text from the source" /><p className="max-h-72 overflow-y-auto whitespace-pre-wrap p-4 text-sm text-muted">{a.body_text}</p></Card>
      )}
    </div>
  );
}

export default function Intelligence() {
  const { id } = useParams();
  return (
    <div className="space-y-6">
      <PageHead className={cn(id && "hidden lg:block")} index="04" eyebrow="AI analysis" title={<>AI <em>intelligence</em></>} />
      <div className="grid gap-6 lg:grid-cols-[24rem_minmax(0,1fr)]">
        <div className={cn(id && "hidden lg:block", "lg:sticky lg:top-24 lg:self-start")}><List selected={id} /></div>
        <div className={cn(!id && "hidden lg:block")}>{id ? <Detail key={id} id={id} /> : <Card><Empty title="Select an announcement" hint="Choose an item on the left to see the full AI analysis, figures, risks and the original source." /></Card>}</div>
      </div>
    </div>
  );
}

