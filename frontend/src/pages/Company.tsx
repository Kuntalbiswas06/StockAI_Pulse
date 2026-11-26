import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, Star } from "lucide-react";
import { Badge, Button, Card, CardHeader, Empty, ErrorBox, Input, PageHead, Pagination, Skeleton } from "@/components/ui/primitives";
import { ExchangeTag, ImportanceBadge, SentimentBadge } from "@/components/badges";
import { NewsRow } from "@/components/NewsRow";
import { useApp } from "@/context/AppContext";
import { useDebounce } from "@/hooks/useDebounce";
import { cn, fmtTime, relTime, sentimentMeta } from "@/lib/utils";
import { del, get, post } from "@/services/api";
import type { CompanyData, Sentiment } from "@/types";

function Finder() {
  const [q, setQ] = useState("");
  const dq = useDebounce(q);
  const res = useQuery({ queryKey: ["company-search", dq], queryFn: () => get<{ items: { ticker: string; company: string | null; exchanges: string[]; announcements: number; last_seen: string }[] }>("/api/companies/search", { q: dq }), enabled: dq.trim().length > 0 });
  return (
    <div className="space-y-3">
      <div className="relative"><Search className="pointer-events-none absolute left-4 top-3 size-4 text-muted" /><Input className="pl-11" placeholder="Search any monitored company or ticker" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search companies" autoFocus /></div>
      {dq.trim() && (
        <Card>{res.isLoading ? <Skeleton className="m-3 h-16" /> : res.error ? <ErrorBox error={res.error} /> : res.data?.items.length === 0 ? <Empty title="No monitored company matches" hint="Companies appear once an announcement for them has been collected." /> :
          <ul className="divide-y divide-line">{res.data?.items.map((c) => (
            <li key={c.ticker}><Link to={`/company/${c.ticker}`} className="flex flex-wrap items-center gap-2 px-4 py-3 hover:bg-ink/[0.03]"><span className="mono w-24 text-accent">{c.ticker}</span><span className="min-w-0 flex-1 truncate">{c.company}</span>
              {c.exchanges.map((e) => <ExchangeTag key={e} exchange={e} />)}<span className="num text-xs text-muted">{c.announcements} announcements, last {relTime(c.last_seen)}</span></Link></li>))}</ul>}</Card>
      )}
      {!dq.trim() && <Card><Empty title="Look up a company" hint="See its profile, announcement history, results, AI analysis history and event timeline." /></Card>}
    </div>
  );
}

function Profile({ ticker }: { ticker: string }) {
  const [page, setPage] = useState(1);
  const { timezone, toast } = useApp();
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["announcements", "company", ticker, page], queryFn: () => get<CompanyData>(`/api/companies/${ticker}`, { page }) });
  const wl = useMutation({
    mutationFn: async () => data?.profile.on_watchlist
      ? del(`/api/watchlist/${data.profile.watchlist_id}`)
      : post("/api/watchlist", { exchange: data!.profile.market === "US" ? "US" : data!.profile.exchanges.includes("NSE") ? "NSE" : "BSE", symbol: ticker, name: data!.profile.company }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["announcements", "company", ticker] }); qc.invalidateQueries({ queryKey: ["watchlist"] }); },
    onError: (e: Error) => toast("error", e.message),
  });
  if (error) return <ErrorBox error={error} retry={() => refetch()} />;
  if (isLoading || !data) return <div className="space-y-3"><Skeleton className="h-28" /><Skeleton className="h-64" /></div>;
  const p = data.profile;
  const total = Object.values(p.sentiment_mix).reduce((a, b) => a + b, 0);
  return (
    <div className="space-y-6">
      <Card className="p-5 md:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><div className="flex flex-wrap items-center gap-2"><h1 className="display text-[clamp(32px,3.6vw,56px)]">{p.company ?? p.ticker}</h1><span className="mono text-accent">{p.ticker}</span>{p.exchanges.map((e) => <ExchangeTag key={e} exchange={e} />)}</div>
            <p className="mt-1 text-sm text-muted">{p.market === "US" ? "US market" : "Indian market"}{p.cik ? ` · CIK ${p.cik}` : ""}{p.security_code ? ` · BSE code ${p.security_code}` : ""} · {p.announcement_count} stored announcements</p></div>
          <Button onClick={() => wl.mutate()} loading={wl.isPending}><Star className={cn("size-4", p.on_watchlist && "fill-accent text-accent")} />{p.on_watchlist ? "On watchlist" : "Add to watchlist"}</Button>
        </div>
        {total > 0 && <div className="mt-4"><div className="mb-1 text-xs text-muted">AI sentiment across analysed announcements</div>
          <div className="flex h-2 overflow-hidden rounded bg-panel-2">{Object.entries(p.sentiment_mix).map(([s, n]) => <div key={s} className={sentimentMeta[s as Sentiment]?.bar} style={{ width: `${(n / total) * 100}%` }} title={`${sentimentMeta[s as Sentiment]?.label}: ${n}`} />)}</div></div>}
        {p.top_categories.length > 0 && <div className="mt-3 flex flex-wrap gap-1.5">{p.top_categories.map((c) => <Badge key={c.category} className="bg-panel-2 text-muted">{c.category} · {c.count}</Badge>)}</div>}
      </Card>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_24rem]">
        <Card>
          <CardHeader title="Announcements and AI analysis history" />
          {data.announcements.map((a) => <NewsRow key={a.id} a={a} />)}
          <Pagination page={page} pages={data.pages} onChange={setPage} />
        </Card>
        <div className="space-y-6">
          <Card><CardHeader title="Event timeline" />
            <ol className="relative space-y-3 p-4 pl-6 before:absolute before:bottom-4 before:left-[19px] before:top-4 before:w-px before:bg-line-2">
              {data.timeline.slice(0, 15).map((t) => (
                <li key={t.id} className="relative"><span className={cn("absolute -left-[17px] top-1.5 size-2 rounded-full", t.sentiment ? sentimentMeta[t.sentiment].bar : "bg-line-2")} />
                  <Link to={`/intel/${t.id}`} className="text-sm hover:text-accent">{t.headline}</Link>
                  <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted"><span className="mono">{fmtTime(t.at, timezone, { date: true })}</span>{t.event_type && <span>{t.event_type}</span>}<ImportanceBadge value={t.importance} /></div></li>))}
            </ol></Card>
          <Card><CardHeader title="Previous financial results" />
            {data.financial_results.length === 0 ? <p className="p-4 text-sm text-muted">No results announcements found yet.</p> :
              <ul className="divide-y divide-line">{data.financial_results.map((r) => <li key={r.id}><Link to={`/intel/${r.id}`} className="block px-4 py-2.5 hover:bg-ink/[0.03]"><div className="text-sm">{r.headline}</div><div className="mt-1 flex items-center gap-2"><SentimentBadge value={r.ai_sentiment} /><span className="mono text-[11px] text-muted">{fmtTime(r.published_at ?? r.detected_at, timezone, { date: true })}</span></div></Link></li>)}</ul>}</Card>
        </div>
      </div>
    </div>
  );
}

export default function Company() {
  const { ticker } = useParams();
  const nav = useNavigate();
  return (
    <div className="space-y-6">
      <PageHead index="05" eyebrow="Research" title={<>Company <em>research</em></>} action={ticker ? <Button size="sm" onClick={() => nav("/company")}><Search className="size-4" />New search</Button> : undefined} />
      {ticker ? <Profile key={ticker} ticker={ticker} /> : <Finder />}
    </div>
  );
}
