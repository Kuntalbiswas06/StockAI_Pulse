import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Brain, Cpu, Database, Server, Star } from "lucide-react";
import { Card, CardHeader, Empty, ErrorBox, PageHead, Skeleton } from "@/components/ui/primitives";
import { NewsRow } from "@/components/NewsRow";
import { SentimentBadge, ImportanceBadge } from "@/components/badges";
import { cn, relTime } from "@/lib/utils";
import { get } from "@/services/api";
import type { DashboardData, ServicesHealth, SourceHealth, WatchEntry } from "@/types";

function Stat({ label, value, tone, to }: { label: string; value: number | string; tone?: string; to?: string }) {
  const inner = (
    <div className="group border-b border-line py-5 pr-4">
      <div className="label text-accent">{label}</div>
      <div className={cn("display num mt-2 text-[clamp(44px,4.4vw,72px)] transition-transform duration-500 [transition-timing-function:var(--ease)] group-hover:translate-x-1", tone)}>{typeof value === "number" ? value.toLocaleString() : value}</div>
    </div>
  );
  return to ? <Link to={to} className="block">{inner}</Link> : inner;
}

const STATUS_TONE: Record<string, string> = { healthy: "bg-pos", up: "bg-pos", degraded: "bg-accent", down: "bg-neg", disabled: "bg-muted", unknown: "bg-muted" };
function Dot({ s }: { s: string }) { return <span className={cn("size-2 shrink-0 rounded-full", STATUS_TONE[s] ?? "bg-muted")} aria-hidden />; }

function SourceRow({ s }: { s: SourceHealth }) {
  return (
    <li className="flex items-start gap-2.5 border-b border-line px-3.5 py-2.5 last:border-0">
      <span className="mt-1.5"><Dot s={s.status} /></span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline justify-between gap-x-2"><span className="mono text-sm">{s.source}</span><span className="text-xs capitalize text-muted">{s.status}</span></div>
        {s.status === "healthy" || s.status === "disabled" ? (
          <p className="text-xs text-muted">{s.status === "disabled" ? "Disabled in settings" : `Last success ${relTime(s.last_success_at)}`}{s.last_stats ? ` · ${s.last_stats.new} new, ${s.last_stats.duplicate} seen` : ""}</p>
        ) : <p className="break-words text-xs text-neg">{s.last_error ?? "No data yet"}{s.consecutive_failures ? ` (${s.consecutive_failures} failures)` : ""}</p>}
      </div>
    </li>
  );
}

export default function Dashboard() {
  const dash = useQuery({ queryKey: ["dashboard"], queryFn: () => get<DashboardData>("/api/dashboard"), refetchInterval: 30_000 });
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<ServicesHealth>("/api/health/services"), refetchInterval: 20_000 });
  const wl = useQuery({ queryKey: ["watchlist"], queryFn: () => get<{ items: WatchEntry[] }>("/api/watchlist") });
  const d = dash.data;

  if (dash.error) return <ErrorBox error={dash.error} retry={() => dash.refetch()} />;
  const aiHealth = health.data?.ai_worker;

  return (
    <div className="space-y-8">
      <PageHead index="01" eyebrow="Dashboard" title={<>Market <em>pulse</em></>} sub={`Counts are for today in ${d?.timezone ?? "your timezone"}`} />

      <div className="grid grid-cols-2 gap-x-5 border-t border-line sm:grid-cols-3 xl:grid-cols-6">
        {!d ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="my-3 h-28" />) : <>
          <Stat label="Monitored companies" value={d.monitored_companies} />
          <Stat label="Announcements today" value={d.today.total} to="/news" />
          <Stat label="Critical" value={d.today.critical} tone="text-crit" to="/search" />
          <Stat label="High importance" value={d.today.high} tone="text-accent" />
          <Stat label="Positive" value={d.today.positive} tone="text-pos" />
          <Stat label="Negative" value={d.today.negative} tone="text-neg" />
        </>}
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="min-w-0 space-y-6 xl:col-span-2">
          <Card>
            <CardHeader title="Sentiment, last 12 hours" action={<span className="label hidden text-faint sm:inline">AI-classified / hour</span>} />
            <div className="h-52 px-2 pb-2 pt-3" role="img" aria-label="Stacked bar chart of positive, neutral and negative announcements per hour">
              {!d ? <Skeleton className="h-full" /> : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.sentiment_by_hour} margin={{ left: -18, right: 4, top: 4 }}>
                    <CartesianGrid stroke="rgba(244,242,238,0.10)" vertical={false} />
                    <XAxis dataKey="hour" tick={{ fill: "rgba(244,242,238,0.5)", fontSize: 11, fontFamily: "JetBrains Mono, monospace" }} tickLine={false} axisLine={false} interval="preserveStartEnd" />
                    <YAxis allowDecimals={false} tick={{ fill: "rgba(244,242,238,0.5)", fontSize: 11, fontFamily: "JetBrains Mono, monospace" }} tickLine={false} axisLine={false} />
                    <Tooltip cursor={{ fill: "rgba(244,242,238,0.05)" }} contentStyle={{ background: "#0a0b10", border: "1px solid rgba(244,242,238,0.24)", borderRadius: 12, fontSize: 12, color: "#f4f2ee" }} />
                    <Bar dataKey="positive" stackId="a" fill="#5fd39a" name="Positive" />
                    <Bar dataKey="neutral" stackId="a" fill="#3d4050" name="Neutral" />
                    <Bar dataKey="negative" stackId="a" fill="#ff5a5f" name="Negative" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title="Latest breaking news" action={<Link to="/news" className="label text-accent hover:underline">All news</Link>} />
            {!d ? <Skeleton className="m-3 h-24" /> : d.latest_important.length === 0 ?
              <Empty title="No critical or high-importance news yet" hint="Items appear here once the AI worker has analysed announcements. Check source and AI status on the right." /> :
              d.latest_important.map((a) => <NewsRow key={a.id} a={a} />)}
          </Card>
        </div>

        <div className="min-w-0 space-y-6">
          <Card>
            <CardHeader title="AI processing" />
            <div className="space-y-2 p-3.5 text-sm">
              <div className="flex items-center gap-2"><Brain className="size-4 text-muted" /><span className="flex-1">Worker</span><Dot s={aiHealth?.status ?? "unknown"} /><span className="capitalize">{aiHealth?.status ?? "unknown"}</span></div>
              <div className="flex items-center gap-2"><Cpu className="size-4 text-muted" /><span className="flex-1">Ollama</span><Dot s={health.data?.ollama.status ?? "unknown"} /><span>{health.data?.ollama.status === "up" ? (health.data.ollama.model_installed ? health.data.ollama.configured_model : "model not installed") : health.data ? "down" : "checking"}</span></div>
              <div className="grid grid-cols-3 gap-2 pt-1 text-center">
                <div className="rounded-lg border border-line p-2.5"><div className="display num text-3xl">{d?.queue?.analysis ?? "-"}</div><div className="label text-faint">Queued</div></div>
                <div className="rounded-lg border border-line p-2.5"><div className="display num text-3xl">{d?.ai.waiting ?? "-"}</div><div className="label text-faint">Waiting</div></div>
                <div className={cn("rounded-lg border p-2.5", d && d.ai.failed > 0 ? "border-neg/40 bg-neg/10" : "border-line")}><div className="display num text-3xl">{d?.ai.failed ?? "-"}</div><div className="label text-faint">Failed</div></div>
              </div>
              {health.data?.ollama.status === "down" && <p className="text-xs text-accent">Ollama is unreachable. News is still being collected and queued; analysis resumes automatically.</p>}
              {health.data?.ollama.status === "up" && health.data.ollama.model_installed === false && <p className="text-xs text-accent">Model not installed. Run <span className="mono">docker compose run --rm ollama-init</span>.</p>}
            </div>
          </Card>

          <Card>
            <CardHeader title="Collector health" />
            {!health.data ? <Skeleton className="m-3 h-20" /> : health.data.collectors.length === 0 ? <p className="p-4 text-sm text-muted">No collector has reported yet. The news-collector service reports after its first poll.</p> :
              <ul>{health.data.collectors.map((s) => <SourceRow key={s.source} s={s} />)}</ul>}
          </Card>

          <Card>
            <CardHeader title="Infrastructure" />
            <ul className="divide-y divide-line text-sm">
              {([["MongoDB", health.data?.mongodb, Database], ["Redis", health.data?.redis, Server]] as const).map(([n, s, Icon]) => (
                <li key={n} className="flex items-center gap-2 px-3.5 py-2.5"><Icon className="size-4 text-muted" /><span className="flex-1">{n}</span><Dot s={s?.status ?? "unknown"} /><span className="num text-xs text-muted">{s?.latency_ms !== undefined ? `${s.latency_ms} ms` : s?.status ?? ""}</span></li>
              ))}
            </ul>
          </Card>

          <Card>
            <CardHeader title="Watchlist activity" action={<Link to="/watchlist" className="label text-accent hover:underline">Manage</Link>} />
            {!wl.data ? <Skeleton className="m-3 h-16" /> : wl.data.items.length === 0 ? <Empty title="Your watchlist is empty" hint="Add stocks to get higher-priority alerts." /> : (
              <ul className="divide-y divide-line">
                {wl.data.items.filter((w) => w.latest).slice(0, 6).map((w) => (
                  <li key={w.id}><Link to={`/intel/${w.latest!.id}`} className="flex items-center gap-2 px-3.5 py-2.5 hover:bg-ink/[0.03]">
                    <Star className="size-3.5 fill-accent text-accent shrink-0" /><span className="mono w-20 shrink-0 text-sm text-accent">{w.symbol}</span>
                    <span className="min-w-0 flex-1 truncate text-xs text-muted">{w.latest!.headline}</span><SentimentBadge value={w.latest!.ai_sentiment} /><ImportanceBadge value={w.latest!.ai_importance} />
                  </Link></li>
                ))}
                {wl.data.items.every((w) => !w.latest) && <li className="p-4 text-sm text-muted">No announcements for your watchlist yet.</li>}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
